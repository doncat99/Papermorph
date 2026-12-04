"""Host-owned runtime acceptance; serves only the candidate book, never Studio APIs."""
import argparse
import asyncio
import functools
import json
import re
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from playwright.async_api import async_playwright


PLACEHOLDERS = re.compile(r'\b(?:SERIES TITLE|EPISODE TITLE|CHAPTER TITLE|One line about the series\.|One sentence: what this is and who it is for\.|Describe the (?:cover )?still\.)', re.I)
HOLD_SECONDS = .6
DURATION_OVERRUN_TOLERANCE = 1.0


def beat_duration_evidence(end, pre, voice_duration):
    """Return Papermorph's timeline overrun beyond voice plus its normal end hold."""
    overrun = end - pre - voice_duration - HOLD_SECONDS
    return {
        'voice': round(pre + voice_duration, 3),
        'timeline': round(end, 3),
        'overrun': round(overrun, 3),
        'passed': overrun <= DURATION_OVERRUN_TOLERANCE,
    }


class StaticBook(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def list_directory(self, _):
        self.send_error(404)


async def check(book, report, tier, language):
    evidence = {'version': 1, 'passed': False, 'errors': [], 'pages': [], 'beats': [], 'timelines': []}
    report.parent.mkdir(parents=True, exist_ok=True)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(StaticBook, directory=str(book)))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{httpd.server_port}/'
    errors = evidence['errors']
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
            context = await browser.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block', accept_downloads=False)

            async def local_only(route):
                if route.request.url.startswith((base, 'data:', 'blob:')):
                    await route.continue_()
                else:
                    errors.append('External request blocked: ' + route.request.url)
                    await route.abort()

            await context.route('**/*', local_only)
            page = await context.new_page()
            page.set_default_timeout(10000)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('response', lambda r: r.status >= 400 and not r.url.endswith('/favicon.ico') and errors.append(f'HTTP {r.status}: {r.url}'))
            def request_failed(request):
                # Navigation after playback intentionally cancels the old page's media request.
                failure = request.failure or ''
                if 'ERR_ABORTED' not in failure:
                    errors.append(f'Request failed ({failure or "unknown"}): {request.url}')
            page.on('requestfailed', request_failed)
            page.on('console', lambda m: m.type == 'error' and errors.append(m.text))

            async def load(relative, viewport):
                await page.set_viewport_size(viewport)
                response = await page.goto(base + quote(relative, safe='/'), wait_until='networkidle', timeout=20000)
                if not response or response.status != 200:
                    raise ValueError('Page does not load: ' + relative)
                text = await page.evaluate('document.title + "\\n" + document.body.innerText + "\\n" + [...document.images].map(i=>i.alt).join("\\n")')
                if not text.strip() or PLACEHOLDERS.search(text):
                    errors.append('Empty page or template placeholder: ' + relative)
                if await page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'):
                    errors.append('Horizontal overflow: ' + relative)
                evidence['pages'].append({'path': relative, 'width': viewport['width']})

            pages = sorted(book.rglob('*.html'))
            if not pages:
                raise ValueError('No HTML pages')
            if tier not in ('scroll', 'explore') and not any(re.fullmatch(r'ch\d+/index.html', p.relative_to(book).as_posix()) for p in pages):
                raise ValueError('No playable chapter pages')
            for path in pages:
                relative = path.relative_to(book).as_posix()
                await load(relative, {'width': 1280, 'height': 900})
                engine = await page.evaluate('typeof BEATS !== "undefined" && typeof seek === "function"')
                if re.fullmatch(r'ch\d+/index.html', relative) and not engine:
                    errors.append('Chapter did not boot the engine: ' + relative)
                if engine:
                    chapter_language = await page.evaluate('typeof CHAPTER === "object" ? CHAPTER.language : null')
                    if chapter_language != language:
                        errors.append('Chapter language differs from request: ' + relative)
                    beats = await page.evaluate('BEATS.map(b=>({id:b.id,pre:b.pre||0,timing:TIMINGS[b.id]}))')
                    if not beats:
                        errors.append('No beats: ' + relative)
                    # The scene generator must supply the baked manifest consumed by paperCam.
                    manifest = await page.evaluate('typeof paperCam === "function" ? (typeof SETS === "undefined" ? false : Object.values(SETS).every(s=>Array.isArray(s)&&s.length&&s.every(l=>typeof l.name==="string"&&Number.isFinite(l.k)&&Array.isArray(l.box)&&l.box.length===4&&l.box.every(Number.isFinite)))) : true')
                    if not manifest:
                        errors.append('paperCam requires baked layer arrays: ' + relative)
                    for i, beat in enumerate(beats):
                        timing = beat.get('timing') or {}
                        if not timing.get('silent') and (not timing.get('cues') or timing.get('dur', 0) <= 0):
                            errors.append('Missing narration timing/captions: ' + relative + ':' + beat['id'])
                        if not timing.get('silent'):
                            audio_path = path.parent / 'audio' / language / (beat['id'] + '.mp3')
                            if not audio_path.is_file():
                                errors.append('Missing narration clip: ' + relative + ':' + beat['id'])
                        for fraction in (0, .5, .98):
                            await page.evaluate('i=>seek(i,false)', i)
                            await page.evaluate('f=>{P.t=Math.max(0,P.end*f);evalTo(P.t)}', fraction)
                            await page.wait_for_timeout(100)
                        if not timing.get('silent'):
                            await page.evaluate('i=>seek(i,false)', i)
                            try:
                                await page.wait_for_function('P.audio && (P.audio.readyState >= 1 || P.audio.error)', timeout=10000)
                                media = await page.evaluate('P.audio ? {duration:P.audio.duration,error:P.audio.error?.message||P.audio.error?.code||null} : null')
                                if not media or media['error'] or not isinstance(media['duration'], (int, float)):
                                    errors.append(f'Narration clip could not be decoded: {relative}:{beat["id"]} ({media})')
                                elif abs(media['duration'] - timing['dur']) > .25:
                                    errors.append(f'Narration file/timing mismatch: {relative}:{beat["id"]} file {media["duration"]:.3f}s, timing {timing["dur"]:.3f}s')
                            except Exception as exc:
                                errors.append(f'Narration metadata unavailable: {relative}:{beat["id"]} ({exc})')
                            end = await page.evaluate('P.end')
                            duration = beat_duration_evidence(end, beat['pre'], timing['dur'])
                            duration['path'] = relative
                            duration['beat'] = beat['id']
                            evidence['timelines'].append(duration)
                            if not duration['passed']:
                                errors.append(
                                    f"Narration/timeline mismatch: {relative}:{beat['id']} "
                                    f"voice {duration['voice']:.2f}s, timeline {duration['timeline']:.2f}s "
                                    f"({duration['overrun']:+.2f}s beyond Papermorph's normal hold)"
                                )
                        evidence['beats'].append(relative + ':' + beat['id'])
                    if beats:
                        await page.evaluate('()=>{seek(0,false);P.t=Math.min(P.end,1.5);evalTo(P.t)}')
                        stage = page.locator('#stage')
                        if not await stage.count() or not await stage.is_visible():
                            errors.append('Missing visible stage: ' + relative)
                        else:
                            await stage.screenshot(path=str(report.parent / (path.parent.name + '-stage.png')))
                        cover = page.locator('#cover')
                        if await cover.is_visible():
                            await cover.click()
                        await page.wait_for_timeout(300)
                        playback = await page.evaluate('({playing:P.playing, audio:P.audio ? {error:P.audio.error?.code||0,ready:P.audio.readyState}:null})')
                        if not playback['playing'] or (any(not (b.get('timing') or {}).get('silent') for b in beats) and not playback['audio']):
                            errors.append('Chapter playback did not start: ' + relative)
                        if playback['audio'] and playback['audio']['error']:
                            errors.append('Narration playback error: ' + relative)
                elif tier == 'scroll':
                    height = await page.evaluate('document.documentElement.scrollHeight')
                    for y in range(0, height, 600):
                        await page.evaluate('y=>scrollTo(0,y)', y)
                        await page.wait_for_timeout(100)
                elif tier == 'explore':
                    # The upstream checker drives the map's cards, people, years and narration.
                    import sys
                    scripts = Path(__file__).resolve().parent.parent / '.claude/skills/papermorph/scripts'
                    sys.path.insert(0, str(scripts))
                    from explore import play_year
                    if await page.evaluate('!!window.MAP'):
                        await page.locator('#begin').click()
                        first, last = await page.evaluate('[MAP.first,MAP.last]')
                        for year in range(first, last + 1):
                            if year != first:
                                await page.evaluate('MAP.go(1)')
                            await play_year(page)
                await load(relative, {'width': 390, 'height': 844})
                await page.screenshot(path=str(report.parent / (relative.replace('/', '-') + '-mobile.png')))
            await context.close()
            await browser.close()
        evidence['passed'] = not errors
    except Exception as exc:
        errors.append(str(exc))
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()
        report.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    return evidence


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--book', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--tier', required=True)
    parser.add_argument('--language', required=True)
    args = parser.parse_args()
    result = asyncio.run(check(args.book.resolve(), args.report, args.tier, args.language))
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result['passed'] else 1)
