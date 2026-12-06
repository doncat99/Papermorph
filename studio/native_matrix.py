"""Papermorph production units and native responsibility matrix.

This is deliberately data-only: the runner imports it to choose a topology and
the UI/API can expose the same contract without inventing a second content
format.
"""

TIER_EXECUTION = {
    'picture': {
        'unit': 'scene',
        'shared': ('story', 'sound', 'sets', 'cast'),
        # `shot.py` emits representative full-size shots plus the chapter
        # contact sheet, so use the same plural receipt name as the runner.
        'checks': ('strip', 'shots', 'cuts', 'still', 'playlog'),
        # The host runs lint once for the assembled chapter. The coordinator
        # then runs check/episode contact sheets and perf once per chNN, after
        # all scene workers have joined their outputs.
        'episodeChecks': ('lint', 'check', 'shots', 'cuts', 'perf'),
        'delivery': ('static', 'mp4', 'srt'),
    },
    'lesson': {
        'unit': 'chapter',
        'shared': ('chapter-map', 'style', 'components', 'sound'),
        'checks': ('lint', 'check', 'strip', 'shots', 'cuts', 'still', 'playlog',
                   'check-blank', 'overlap', 'perf'),
        'episodeChecks': (),
        'delivery': ('static', 'scorm', 'item-bank'),
    },
    'documentary': {
        'unit': 'chapter',
        'shared': ('outline', 'research', 'storyboard', 'art', 'sound'),
        'checks': ('lint', 'check', 'strip', 'shots', 'cuts', 'still', 'playlog', 'review'),
        'episodeChecks': ('perf', 'exported-video-review'),
        'delivery': ('static', 'mp4', 'srt'),
    },
    'shorts': {
        'unit': 'episode',
        'shared': ('series', 'scripts', 'storyboard', 'art', 'sound'),
        'checks': ('lint', 'check', 'strip', 'shots', 'cuts', 'still', 'playlog', 'review'),
        'episodeChecks': ('perf', 'exported-video-review'),
        'delivery': ('static', 'mp4', 'srt'),
    },
    'scroll': {
        'unit': 'page',
        'shared': ('research', 'step-list', 'cards', 'pictures'),
        'checks': ('scroll-e2e',),
        'episodeChecks': (),
        'delivery': ('static',),
    },
    'explore': {
        'unit': 'map-page',
        'shared': ('map-data', 'events', 'states', 'people', 'narration'),
        'checks': ('explore-check', 'explore-shots', 'explore-perf'),
        'episodeChecks': (),
        'delivery': ('static',),
    },
}


def execution_for(tier):
    try:
        return TIER_EXECUTION[tier]
    except KeyError as exc:
        raise ValueError(f'Unsupported Papermorph tier: {tier}') from exc


def canonical_outputs(tier, language='en', chapters=None, book=None):
    """Return project-relative native outputs for the selected tier.

    The native repository has two distinct roots: authored material under
    ``books/<book>`` and playable material under ``site/<book>``. Keep that
    distinction in each path so callers cannot accidentally validate site
    files below the books directory.
    """
    book_token = book or '{book}'
    outputs = {
        'picture': (
            'books/{book}/story.md', 'books/{book}/storyboard.md',
            'books/{book}/style.json', 'books/{book}/art/sets.js',
            'books/{book}/shared-kit.md', 'site/{book}/index.html',
            'site/{book}/img/sets/sets.js', 'site/{book}/{chapter}/index.html',
            'site/{book}/{chapter}/audio/{language}/timings.js',
        ),
        'lesson': (
            'books/{book}/style.json', 'books/{book}/chapters.md',
            'books/{book}/{chapter_source}', 'site/{book}/index.html',
            'site/{book}/{chapter}/index.html',
            'site/{book}/{chapter}/audio/{language}/timings.js',
        ),
        'documentary': (
            'books/{book}/storyboard.md', 'books/{book}/style.json',
            'books/{book}/art/found/SOURCES.tsv', 'site/{book}/index.html',
            'site/{book}/{chapter}/index.html',
            'site/{book}/{chapter}/audio/{language}/timings.js',
        ),
        'shorts': (
            'books/{book}/{chapter}-script.md', 'books/{book}/style.json',
            'site/{book}/index.html', 'site/{book}/{chapter}/index.html',
            'site/{book}/{chapter}/audio/{language}/timings.js',
        ),
        # Scroll has no engine, chapter folders, or narration. Its authored
        # steps live in index.html and the canvas drawing in story.js.
        'scroll': ('books/{book}/style.json', 'site/{book}/index.html',
                   'site/{book}/story.js'),
        # Explore uses its own clock/data model and stores narration timings
        # under the chosen language instead of per-chapter audio folders.
        'explore': (
            'books/{book}/style.json', 'site/{book}/index.html',
            'site/{book}/lib/story.js', 'site/{book}/lib/events.js',
            'site/{book}/lib/states.js', 'site/{book}/lib/sprite.js',
            'site/{book}/audio/{language}/timings.js',
        ),
    }
    try:
        chapter_ids = chapters or ['ch01']
        paths = []
        for pattern in outputs[tier]:
            if '{chapter}' in pattern:
                for chapter in chapter_ids:
                    paths.append(pattern.format(book=book_token, chapter=chapter,
                                                chapter_source=f'chapters/{chapter}.md',
                                                language=language))
            elif '{chapter_source}' in pattern:
                paths.extend(pattern.format(book=book_token, chapter_source=f'chapters/{chapter}.md',
                                             language=language) for chapter in chapter_ids)
            else:
                paths.append(pattern.format(book=book_token, language=language))
        return tuple(paths)
    except KeyError as exc:
        raise ValueError(f'Unsupported Papermorph tier: {tier}') from exc
