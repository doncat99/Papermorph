"""Host-owned runtime acceptance; serves only the candidate book, never Studio APIs."""
import argparse
import asyncio
import functools
import hashlib
import json
import re
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote



PLACEHOLDERS = re.compile(r'\b(?:SERIES TITLE|EPISODE TITLE|CHAPTER TITLE|One line about the series\.|One sentence: what this is and who it is for\.|Describe the (?:cover )?still\.)', re.I)
HOLD_SECONDS = .6
DURATION_OVERRUN_TOLERANCE = 1.0


def structured_runtime_failures(errors, chapter=None):
    rules = (
        ('Missing narration timing/captions:', 'audio.timing-captions'),
        ('Missing narration clip:', 'audio.missing-clip'),
        ('Narration clip could not be decoded:', 'audio.decode'),
        ('Narration file/timing mismatch:', 'audio.duration-mismatch'),
        ('Narration/timeline mismatch:', 'audio.timeline-overrun'),
        ('paperCam requires baked layer arrays:', 'scene.baked-layer-manifest'),
        ('Chapter did not boot the engine:', 'engine.chapter-boot'),
        ('Chapter language differs from request:', 'chapter.language'),
        ('No beats:', 'chapter.empty-timeline'),
        ('Horizontal overflow:', 'layout.horizontal-overflow'),
        ('Empty page or template placeholder:', 'page.placeholder'),
        ('External request blocked:', 'security.external-request'),
    )
    failures = []
    for message in errors:
        if message.startswith('Selected cast must visibly use articulated artwork:'):
            continue  # The cast checker emits richer role, part, transform and sample evidence.
        rule_id = next((rule for prefix, rule in rules if message.startswith(prefix)), 'runtime.chapter-check')
        location = re.search(r'((?:ch\d+/)?index\.html)(?::([^:\s]+))?', message)
        related = [location.group(1)] if location else []
        beat = location.group(2) if location else None
        duration = re.search(r'file ([\d.]+)s, timing ([\d.]+)s', message)
        overrun = re.search(r'voice ([\d.]+)s, timeline ([\d.]+)s \(([+-]?[\d.]+)s beyond', message)
        expected, actual = None, message
        if duration:
            expected = {'audioDurationSeconds': float(duration.group(2))}
            actual = {'audioDurationSeconds': float(duration.group(1))}
        elif overrun:
            expected = {'overrunSecondsAtMost': DURATION_OVERRUN_TOLERANCE}
            actual = {'voiceSeconds': float(overrun.group(1)), 'timelineSeconds': float(overrun.group(2)),
                      'overrunSeconds': float(overrun.group(3))}
        identity = f'{rule_id}:{chapter or "book"}:{beat or ""}:{message}'
        failure = {'failureId': hashlib.sha256(identity.encode()).hexdigest()[:24], 'ruleId': rule_id,
                   'chapter': chapter, 'role': None, 'rigId': None, 'file': None, 'beat': beat,
                   'sampleFractions': [], 'expected': expected, 'actual': actual, 'relatedFiles': related}
        failures.append(failure)
    return failures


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


async def check(book, report, tier, language, cast_bindings=None, chapter=None, partial_cast=False, focus_failure=None):
    from playwright.async_api import async_playwright
    evidence = {'version': 1, 'passed': False, 'errors': [], 'failures': [], 'pages': [], 'beats': [], 'timelines': []}
    report.parent.mkdir(parents=True, exist_ok=True)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(StaticBook, directory=str(book)))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{httpd.server_port}/'
    errors = evidence['errors']
    cast_bindings = cast_bindings or {}
    cast_samples = {rig: {} for rig in cast_bindings}
    focus_rig = focus_failure.get('rigId') if isinstance(focus_failure, dict) else None
    focus_part = focus_failure.get('file') if isinstance(focus_failure, dict) else None
    focus_beat = focus_failure.get('beat') if isinstance(focus_failure, dict) else None
    focus_fractions = set(focus_failure.get('sampleFractions', [])) if isinstance(focus_failure, dict) else set()
    if focus_failure and not focus_fractions:
        focus_fractions = {0, .37, .61, .83, .98}
    if focus_failure and focus_failure.get('ruleId') != 'cast.articulated-part-motion':
        raise ValueError('Unsupported targeted acceptance rule: ' + str(focus_failure.get('ruleId')))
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
            if chapter and tier not in ('scroll', 'explore'):
                pages = [book / chapter / 'index.html']
                if not pages[0].is_file():
                    raise ValueError('Missing chapter: ' + chapter)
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
                        for fraction in ((0, .13, .37, .61, .83, .98) if cast_bindings else (0, .5, .98)):
                            await page.evaluate('i=>seek(i,false)', i)
                            await page.evaluate('f=>{P.t=Math.max(0,P.end*f);evalTo(P.t)}', fraction)
                            await page.wait_for_timeout(100)
                            if fraction in (0, .5, .98, .37):
                                stage_frame = page.locator('#stage')
                                if await stage_frame.count() and await stage_frame.is_visible():
                                    frame_name = f'{path.parent.name}-beat-{i + 1:03d}-{int(fraction * 100):02d}.png'
                                    await stage_frame.screenshot(path=str(report.parent / frame_name))
                            if cast_bindings and (not focus_failure or (beat['id'] == focus_beat and fraction in focus_fractions)):
                                samples = await page.evaluate('''() => [...document.querySelectorAll('#stage image')].flatMap(el => {
                                  const box = el.getBoundingClientRect();
                                  if(box.width < 8 || box.height < 8 || box.right < 0 || box.bottom < 0 || box.left > innerWidth || box.top > innerHeight) return [];
                                  for(let p=el;p;p=p.parentElement){const s=getComputedStyle(p);if(s.display==='none'||s.visibility==='hidden'||Number(s.opacity)<.1)return [];}
                                  const url=new URL(el.getAttribute('href') || el.getAttributeNS('http://www.w3.org/1999/xlink','href'),location.href);
                                  return [{file:decodeURIComponent(url.pathname),transform:el.parentElement.getAttribute('transform')||''}];
                                })''')
                                for rig, binding in cast_bindings.items():
                                    for sample in samples:
                                        for filename in binding['files']:
                                            if sample['file'].endswith('/img/cut/' + filename):
                                                cast_samples[rig].setdefault(filename, []).append({
                                                    'beat': beat['id'], 'fraction': fraction,
                                                    'transform': sample['transform'], 'path': sample['file']})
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
        evidence['cast'] = {}
        if focus_failure:
            if not focus_rig or focus_rig not in cast_bindings:
                errors.append('Targeted acceptance evidence references an unknown character rig: ' + str(focus_rig))
            elif not cast_samples.get(focus_rig):
                errors.append('Targeted acceptance could not observe the requested character part at the requested beat and time')
        for rig, binding in cast_bindings.items():
            if focus_rig and rig != focus_rig:
                continue
            samples = cast_samples[rig]
            part_files = [focus_part] if focus_part else binding['files']
            visible = all(filename in samples for filename in part_files)
            part_evidence = {}
            moving_parts = []
            for filename in part_files:
                observations = samples.get(filename, [])
                transforms = sorted({item['transform'] for item in observations})
                part_evidence[filename] = {'samples': observations, 'distinctTransforms': transforms}
                if not filename.endswith('-body.png') and len(transforms) >= 2:
                    moving_parts.append(filename)
            animated = (focus_part in moving_parts) if focus_failure and focus_rig == rig else bool(moving_parts)
            evidence['cast'][rig] = {'visibleParts': list(samples), 'parts': part_evidence,
                                     'articulated': animated, 'concept': binding['concept']}
            if (not (chapter or partial_cast) or samples) and (not visible or not animated):
                errors.append('Selected cast must visibly use articulated artwork: ' + binding['name'] + ' (' + rig + ')')
                failed_parts = [filename for filename in part_files if filename not in moving_parts and not filename.endswith('-body.png')]
                for filename in (failed_parts or part_files):
                    observations = samples.get(filename, [])
                    evidence['failures'].append({
                        'failureId': f'cast-motion:{chapter or "book"}:{focus_beat or (observations[0]["beat"] if observations else "unknown")}:{rig}:{filename}',
                        'ruleId': 'cast.articulated-part-motion',
                        'chapter': chapter,
                        'role': binding['name'],
                        'rigId': rig,
                        'file': filename,
                        'beat': focus_beat or (observations[0]['beat'] if observations else None),
                        'sampleFractions': sorted({item['fraction'] for item in observations}) or sorted(focus_fractions),
                        'expected': {'distinctTransforms': 'at least 2 for a non-body articulated part'},
                        'actual': {'distinctTransforms': len({item['transform'] for item in observations}),
                                   'samples': observations},
                        'relatedFiles': [chapter_id_path for chapter_id_path in [f'{chapter or ""}/index.html'] if chapter_id_path != '/'],
                    })
        if partial_cast and cast_bindings and not any(cast_samples.values()):
            errors.append('Pilot does not visibly use selected character artwork')
        evidence['failures'].extend(structured_runtime_failures(errors, chapter))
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
    parser.add_argument('--cast-bindings', type=Path)
    parser.add_argument('--partial-cast', action='store_true', help='Pilot scope: require selected artwork for cast actually present; complete books require every cast')
    parser.add_argument('--chapter', choices=[f'ch{i:02d}' for i in range(1, 101)])
    parser.add_argument('--focus-failure', type=Path, help='Run the specified structured acceptance rule and evidence only')
    args = parser.parse_args()
    bindings = json.loads(args.cast_bindings.read_text()) if args.cast_bindings else None
    focus = json.loads(args.focus_failure.read_text()) if args.focus_failure else None
    result = asyncio.run(check(args.book.resolve(), args.report, args.tier, args.language, bindings, args.chapter, args.partial_cast, focus))
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result['passed'] else 1)
