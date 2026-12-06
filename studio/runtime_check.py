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


def structured_runtime_failures(errors, chapter=None):
    rules = (
        ('Missing narration timing/captions:', 'audio.timing-captions'),
        ('Missing narration clip:', 'audio.missing-clip'),
        ('Narration clip could not be decoded:', 'audio.decode'),
        ('Narration file/timing mismatch:', 'audio.duration-mismatch'),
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
        rule_id = next((rule for prefix, rule in rules if message.startswith(prefix)), 'runtime.chapter-check')
        location = re.search(r'((?:ch\d+/)?index\.html)(?::([^:\s]+))?', message)
        related = [location.group(1)] if location else []
        beat = location.group(2) if location else None
        duration = re.search(r'file ([\d.]+)s, timing ([\d.]+)s', message)
        expected, actual = None, message
        if duration:
            expected = {'audioDurationSeconds': float(duration.group(2))}
            actual = {'audioDurationSeconds': float(duration.group(1))}
        identity = f'{rule_id}:{chapter or "book"}:{beat or ""}:{message}'
        failure = {'failureId': hashlib.sha256(identity.encode()).hexdigest()[:24], 'ruleId': rule_id,
                   'chapter': chapter, 'role': None, 'rigId': None, 'file': None, 'beat': beat,
                   'sampleFractions': [], 'expected': expected, 'actual': actual, 'relatedFiles': related}
        failures.append(failure)
    return failures


def beat_duration_evidence(end, pre, voice_duration):
    """Report native beat timing without imposing a Studio duration gate.

    Papermorph deliberately permits ``minDur`` and animation tails to extend a
    beat beyond narration.  Keep this as diagnostic evidence; native lint/check
    remains responsible for actual timing and playback errors.
    """
    overrun = end - pre - voice_duration - HOLD_SECONDS
    return {
        'voice': round(pre + voice_duration, 3),
        'timeline': round(end, 3),
        'overrun': round(overrun, 3),
        'classification': 'informational-native-duration',
        'passed': True,
    }


class StaticBook(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def list_directory(self, _):
        self.send_error(404)


async def check(book, report, tier, language, cast_bindings=None, chapter=None, native_review=False, skip_perf=False, scene=None, native_only=False, contract_hash=None, episode_only=False):
    from playwright.async_api import async_playwright
    evidence = {'version': 1, 'passed': False, 'errors': [], 'failures': [], 'pages': [], 'beats': [], 'timelines': [],
                'scope': 'scene' if native_only else ('chapter' if chapter else 'book'),
                'chapter': chapter, 'scene': scene, 'contractHash': contract_hash}
    report.parent.mkdir(parents=True, exist_ok=True)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(StaticBook, directory=str(book)))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{httpd.server_port}/'
    errors = evidence['errors']
    cast_bindings = cast_bindings or {}
    cast_samples = {rig: {} for rig in cast_bindings}
    native_chapters = []
    try:
        if scene and not native_only:
            raise ValueError('--scene is worker-scoped and requires --native-only; assembled chapter gates run without --scene')
        if native_only:
            if not chapter or not scene or not native_review:
                raise ValueError('--native-only requires --chapter, --scene and --native-review')
            from native_review import run_review
            receipts = await asyncio.to_thread(
                run_review, base, [(chapter, [scene], 0)], report.parent / 'native-review',
                False, scene, False, tier=tier, book=book)
            evidence['nativeReview'] = receipts
            from native_review import tool_fingerprint
            evidence['nativeToolFingerprint'] = tool_fingerprint()
            for receipt in receipts:
                if not receipt['passed']:
                    errors.append(f"Papermorph native {receipt['tool']} failed: {chapter}/{scene} (see {receipt['log']})")
                    evidence['failures'].append({
                        'failureId': f"native:{chapter}:{scene}:{receipt['tool']}",
                        'ruleId': 'papermorph.native-' + receipt['failureKind'],
                        'chapter': chapter, 'scene': scene, 'tool': receipt['tool'],
                        'actual': receipt['diagnostic'], 'relatedFiles': [receipt['log']],
                        'expected': 'Native scene tool must complete successfully; artistic findings require director review',
                    })
            if any(receipt.get('scope') != 'scene' or receipt.get('chapter') != chapter
                   or receipt.get('scene') != scene for receipt in receipts):
                errors.append(f'Native scene evidence escaped its declared scope: {chapter}/{scene}')
            evidence['passed'] = not errors
            return evidence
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
                    beats = await page.evaluate('BEATS.map((b,index)=>({id:b.id,index,pre:b.pre||0,timing:TIMINGS[b.id]}))')
                    if scene:
                        beats = [beat for beat in beats if beat['id'] == scene]
                        if not beats:
                            errors.append('Scene does not exist in chapter: ' + relative + ':' + scene)
                    if not beats and not scene:
                        errors.append('No beats: ' + relative)
                    # The scene generator must supply the baked manifest consumed by paperCam.
                    manifest = await page.evaluate('typeof paperCam === "function" ? (typeof SETS === "undefined" ? false : Object.values(SETS).every(s=>Array.isArray(s)&&s.length&&s.every(l=>typeof l.name==="string"&&Number.isFinite(l.k)&&Array.isArray(l.box)&&l.box.length===4&&l.box.every(Number.isFinite)))) : true')
                    if not manifest:
                        errors.append('paperCam requires baked layer arrays: ' + relative)
                    native_chapters.append((path.parent.name, [b['id'] for b in beats],
                                            sum((b.get('timing') or {}).get('dur', 0) + b['pre'] for b in beats)))
                    for i, beat in enumerate(beats):
                        i = beat['index']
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
                            if cast_bindings:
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
                        evidence['beats'].append(relative + ':' + beat['id'])
                    if beats and not scene:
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
                if not scene and not native_only:
                    await load(relative, {'width': 390, 'height': 844})
                    await page.screenshot(path=str(report.parent / (relative.replace('/', '-') + '-mobile.png')))
            await context.close()
            await browser.close()
        # Sampled visibility is evidence, not a proxy for acting quality or a completeness gate.
        evidence['cast'] = {rig: {'parts': samples, 'concept': cast_bindings[rig]['concept']}
                            for rig, samples in cast_samples.items()}
        evidence['failures'].extend(structured_runtime_failures(errors, chapter))
        if native_review and (native_chapters or tier in ('scroll', 'explore')):
            # This is the coordinator path: no scene argument is allowed here,
            # so chapter gates and the single episode perf pass cannot be
            # accidentally repeated by each scene worker.
            from native_review import run_review
            receipts = await asyncio.to_thread(
                run_review, base, native_chapters, report.parent / 'native-review',
                not skip_perf, None, episode_only, tier=tier, book=book)
            evidence['nativeReview'] = receipts
            from native_review import tool_fingerprint
            evidence['nativeToolFingerprint'] = tool_fingerprint()
            for receipt in receipts:
                if receipt['passed']:
                    continue
                errors.append(f"Papermorph native {receipt['tool']} failed: {receipt['chapter']} (see {receipt['log']})")
                evidence['failures'].append({
                    'failureId': f"native:{receipt['chapter']}:{receipt['tool']}",
                    'ruleId': 'papermorph.native-' + receipt['failureKind'],
                    'chapter': receipt['chapter'], 'tool': receipt['tool'],
                    'actual': receipt['diagnostic'], 'relatedFiles': [receipt['log']],
                    'expected': 'Native tool must complete successfully; artistic findings require director review',
                })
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
    parser.add_argument('--chapter', choices=[f'ch{i:02d}' for i in range(1, 101)])
    parser.add_argument('--native-review', action='store_true', help='Collect upstream dual-browser, motion, sound and performance evidence')
    parser.add_argument('--skip-perf', action='store_true', help='Skip performance profiling for chapter-scoped checks')
    parser.add_argument('--scene', help='Scope native evidence to one owned scene/beat')
    parser.add_argument('--native-only', action='store_true', help='Run one scene native evidence pass without chapter-wide host gates')
    parser.add_argument('--contract-hash', help='Immutable worker contract fingerprint attached to native evidence')
    parser.add_argument('--episode-only', action='store_true', help='Run assembled chapter check and performance profile only; scene evidence belongs to scene workers')
    args = parser.parse_args()
    bindings = json.loads(args.cast_bindings.read_text()) if args.cast_bindings else None
    result = asyncio.run(check(args.book.resolve(), args.report, args.tier, args.language, bindings, args.chapter, args.native_review, args.skip_perf, args.scene, args.native_only, args.contract_hash, args.episode_only))
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result['passed'] else 1)
