#!/usr/bin/env python3
"""Build a static scholarly catalogue from a checked-out public upstream repository."""
import argparse, hashlib, html, json, os, posixpath, re, shutil, subprocess
from datetime import date as calendar_date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.sax.saxutils import escape as xml

UPSTREAM_REPOSITORY = 'alexlegeartis/MathNotSlop'
UPSTREAM = 'https://github.com/' + UPSTREAM_REPOSITORY
LEGACY_UPSTREAM = 'https://github.com/alexlegeartis/OpenSmallProblems'
UPSTREAM_URLS = (UPSTREAM, LEGACY_UPSTREAM)
READER = 'markdown-raw_html-raw_tex-raw_attribute+tex_math_single_backslash+gfm_auto_identifiers'
PKG = re.compile(r'^results/[a-z0-9-]+/[a-z0-9-]+/?$')
LINK = re.compile(r'\[([^\]]+)\]\(([^ )]+)\)')
YEAR = re.compile(r'\b20\d{2}\b')
AUTHOR = 'Alexey Kravatskiy'
CANONICAL_BASE = 'https://mathnotslop.github.io/'
SITE_BRAND = 'Math Not Slop'
SERIES_NAME = 'SLOP: Solving Small and Large Open Problems'
ESC = html.escape

def pandoc(*args, data):
    try:
        import pypandoc
        binary = pypandoc.get_pandoc_path()
    except (ImportError, OSError):
        binary = shutil.which('pandoc')
    if not binary:
        raise RuntimeError('Install the pinned requirements.txt or a system Pandoc.')
    return subprocess.run([binary, '--sandbox', *args], input=data, text=True,
                          capture_output=True, check=True).stdout

def ast(md):
    return json.loads(pandoc('-f', READER, '-t', 'json', data=md))

def overview_latex_documents(tex):
    """Render the published PDF's source, including its bibliography, on the web."""
    doc = re.search(r'\\begin\{document\}(.*?)\\end\{document\}', tex, re.S)
    if not doc:
        raise ValueError('Missing document body in overview.tex.')
    body = doc.group(1).replace(r'\maketitle', '', 1)
    abstract = re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}', body, re.S)
    bib = re.search(r'\\begin\{thebibliography\}\{\d+\}(.*?)\\end\{thebibliography\}', body, re.S)
    if not abstract or not bib:
        raise ValueError('Expected an abstract and bibliography in overview.tex.')
    entries = re.findall(r'\\bibitem\{([a-zA-Z0-9:-]+)\}\s*(.*?)(?=\\bibitem\{|\Z)', bib.group(1), re.S)
    numbers = {key: i for i, (key, _) in enumerate(entries, 1)}
    if not entries or len(entries) != len(numbers):
        raise ValueError('Missing or duplicate reference key in overview.tex.')
    def cite(match):
        links = [(r'\href{\#ref-' + key + '}{[' + str(numbers[key]) + ']}')
                 for key in map(str.strip, match.group(1).split(','))]
        return ', '.join(links)
    main = body[:abstract.start()] + body[abstract.end():bib.start()] + body[bib.end():]
    main = re.sub(r'\\cite\{([^}]+)\}', cite, main)
    if re.search(r'\\cite\b', main):
        raise ValueError('Unsupported citation syntax in overview.tex.')
    refs = '\n'.join(r'\item \hypertarget{overview-text-ref-' + key + '}{' + text.strip() + '}'
                     for key, text in entries)
    main += '\n' + r'\section*{References}' + '\n' + r'\begin{enumerate}' + '\n' + refs + '\n' + r'\end{enumerate}'
    def parse(text):
        return json.loads(pandoc('-f', 'latex', '-t', 'json', data=text))
    return parse(abstract.group(1)), parse(main)

def plain(v):
    if isinstance(v, dict):
        t, c = v.get('t'), v.get('c')
        if t == 'Str': return c
        if t in ('Space','SoftBreak','LineBreak'): return ' '
        if t in ('Link','Image'): return plain(c[1])
        if t in ('Code','Math'): return c[1]
        if t == 'Header': return plain(c[2])
        return plain(c)
    if isinstance(v, list): return ''.join(plain(x) for x in v)
    return ''

def render_package_facts(block):
    """Turn README metadata tables into a responsive HTML definition list."""
    if block['t'] != 'Table':
        return block
    attrs, caption, specs, head, bodies, foot = block['c']
    if (attrs != ['', [], []] or caption != [None, []] or len(head[1]) > 1
            or len(bodies) != 1 or bodies[0][1] or bodies[0][2] or foot[1]):
        return block
    headings = [plain(cell[-1]).strip() for cell in head[1][0][1]] if head[1] else []
    rows = [row[1] for row in bodies[0][3]]
    if any(cell[2:4] != [1, 1] for row in rows for cell in row):
        return block
    labels = ['Area', 'Problem', 'Result', 'Status']
    if headings == labels and len(rows) == 1 and len(rows[0]) == 4:
        facts = list(zip(labels, (cell[-1] for cell in rows[0])))
    elif headings in ([], ['', '']) and len(specs) == 2 and rows and all(len(row) == 2 for row in rows):
        facts = [(plain(row[0][-1]).strip(), row[1][-1]) for row in rows]
        fields = [key for key, _ in facts]
        if fields not in (labels, labels + ['Author']):
            return block
    else:
        return block
    pairs = []
    for label, blocks in facts:
        # Give a long leading formula its own line; the rest of the sentence can wrap.
        if label == 'Result' and blocks and blocks[0]['t'] in ('Plain', 'Para'):
            first, *rest = blocks
            inlines = first['c']
            if (inlines and inlines[0]['t'] == 'Math'
                    and inlines[0]['c'][0]['t'] == 'InlineMath'
                    and len(inlines[0]['c'][1]) > 60):
                formula = {'t': 'Math', 'c': [{'t': 'DisplayMath'}, inlines[0]['c'][1]]}
                tail = inlines[1:]
                while tail and tail[0]['t'] in ('Space', 'SoftBreak'):
                    tail = tail[1:]
                blocks = [{'t': 'Para', 'c': [formula]}]
                if tail:
                    blocks.append({'t': 'Para', 'c': tail})
                blocks.extend(rest)
        pairs.append([[{'t': 'Str', 'c': label}], [blocks]])
    return {'t': 'Div', 'c': [['', ['note-facts'], []],
                             [{'t': 'DefinitionList', 'c': pairs}]]}

def strip_series_imprint(blocks):
    expected = f'Part of {SERIES_NAME}'
    return [block for block in blocks
            if not (block['t'] in {'Plain','Para'}
                    and ' '.join(plain(block).split()).rstrip('.') == expected)]

def strip_repeated_byline(blocks, author, has_page_date):
    # The note page owns its byline. Keep the Markdown untouched for standalone readers.
    month = r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
    date = rf'(?:\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}} {month} \d{{4}}|{month}(?: \d{{1,2}},)? \d{{4}})(?: \(UTC\))?'
    author_line = re.compile(rf'(?:Author:\s*)?{re.escape(author)}\.?(?:\s*(?:·|\|)\s*{date})?', re.I)
    date_line = re.compile(rf'(?:(?:Date|Updated):\s*)?{date}\.?', re.I)
    blocks = list(blocks)
    if not blocks or blocks[0].get('t') != 'Para':
        return blocks
    lines, separators = [[]], []
    for item in blocks[0]['c']:
        if item.get('t') in ('SoftBreak', 'LineBreak'):
            separators.append(item)
            lines.append([])
        else:
            lines[-1].append(item)
    first = plain(lines[0]).strip()
    if not author_line.fullmatch(first):
        return blocks
    # If the page has no date, preserve a joined standalone author-and-date line.
    if not has_page_date and ('·' in first or '|' in first):
        return blocks
    i = 1
    if has_page_date and i < len(lines) and date_line.fullmatch(plain(lines[i]).strip()):
        i += 1
    if i < len(lines):
        rest = list(lines[i])
        for j in range(i + 1, len(lines)):
            rest.extend([separators[j-1], *lines[j]])
        blocks[0] = {'t': 'Para', 'c': rest}
    else:
        blocks.pop(0)
        if has_page_date and blocks and blocks[0].get('t') == 'Para' and date_line.fullmatch(plain(blocks[0]).strip()):
            blocks.pop(0)
    return blocks

def extract_abstract(blocks):
    # Only an authored abstract near the top belongs in this slot.
    for i, block in enumerate(blocks[:3]):
        if block.get('t') == 'Header' and plain(block).casefold().strip().rstrip('.:') == 'abstract':
            level = block['c'][0]
            stop = next((j for j in range(i+1, len(blocks))
                         if blocks[j].get('t') == 'Header' and blocks[j]['c'][0] <= level), len(blocks))
            if stop > i+1:
                return blocks[i+1:stop], blocks[:i]+blocks[stop:]
        if block.get('t') == 'Para' and block['c'] and block['c'][0].get('t') == 'Strong':
            first = plain(block['c'][0]).strip().casefold().rstrip('.:')
            if first == 'abstract':
                rest = block['c'][1:]
                if rest and rest[0]['t'] == 'Space': rest = rest[1:]
                if rest: return [{'t':'Para','c':rest}], blocks[:i]+blocks[i+1:]
    return [], blocks

def is_ai_usage_heading(block):
    return (block.get('t') == 'Header'
            and re.sub(r'[^a-z]+', ' ', plain(block).casefold()).strip()
            in ('ai usage', 'ai use'))

def keep_ai_usage(blocks, keep_one):
    kept, skip_level = [], None
    seen = not keep_one
    for block in blocks:
        if block.get('t') == 'Header' and skip_level is not None and block['c'][0] <= skip_level:
            skip_level = None
        if skip_level is not None:
            continue
        if is_ai_usage_heading(block):
            if seen:
                skip_level = block['c'][0]
                continue
            seen = True
        kept.append(block)
    return kept

def repository_path(url):
    p = urlsplit(url)
    if not p.scheme and not p.netloc:
        return unquote(p.path)
    if url.startswith(tuple(origin + '/' for origin in UPSTREAM_URLS)):
        part = p.path.split('/', 4)
        if len(part) == 5:
            ref_and_path = part[4].split('/', 1)
            if len(ref_and_path) == 2 and part[3] in ('tree', 'blob'):
                return unquote(ref_and_path[1])
    return ''

def read_catalogue(md):
    result, area, supporting = [], '', False
    for line in md.splitlines():
        if line.startswith('## Supporting examples'):
            supporting, area = True, 'Supporting examples'
        elif line.startswith('## ') and supporting:
            break
        elif line.startswith('### '):
            area = line[4:].strip()
        links = [(label, url, repository_path(url)) for label, url in LINK.findall(line)]
        packages = [p.rstrip('/') for _, _, p in links if PKG.fullmatch(p)]
        if not packages:
            continue
        if line.startswith('|'):
            cells = re.split(r'(?<!\\)\|', line.strip().strip('|'), maxsplit=3)
            if len(cells) != 4:
                raise ValueError(f'Cannot parse advertised row {line}')
            problem, summary, status, package_cell = map(str.strip, cells)
            date_match = re.search(r'(?:Proof completed|Proof recorded|Verified through \d+|Conditional proof recorded|Reduction recorded|Posted):\s*([^|]+)$', package_cell)
        elif supporting and line.startswith('- '):
            qa = re.search(r'\*\*Question:\*\* (.*?) \*\*Answer:\*\* (.*?) \*\*Scope:\*\* (.*?)(?: Proof recorded:| Posted:|$)', line)
            if qa:
                problem, summary, status = qa.groups()
            else:
                problem, summary, status = '', '', 'Supporting example.'
            date_match = re.search(r'(?:Proof recorded|Posted):\s*(.+?)[.]?$', line)
        else:
            continue
        result.append({'path':packages[0], 'area':area, 'support':supporting,
                       'problem':problem, 'summary':summary, 'status':status,
                       'date':date_match.group(1).strip() if date_match else ''})
    if not result or len({r['path'].split('/')[-1] for r in result}) != len(result):
        raise ValueError('No advertised results found or duplicate permanent slug.')
    return result

def catalogue_aliases(source, entries):
    aliases_path = source/'note-aliases.json'
    if not aliases_path.is_file() or aliases_path.is_symlink():
        return {}
    aliases = json.loads(aliases_path.read_text(encoding='utf-8'))
    if not isinstance(aliases, dict):
        raise ValueError('Expected a map of old note slugs to catalogue slugs.')
    slugs = {e['path'].split('/')[-1] for e in entries}
    for old, new in aliases.items():
        if (not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', old) or old in slugs
                or not isinstance(new, str) or new not in slugs):
            raise ValueError(f'Invalid note alias: {old}')
    return aliases

def catalogue_publications(source, sha, entries, aliases=None):
    """First listing of each current note on the public upstream main lineage."""
    if not (source/'.git').exists():
        # A detached source archive can be rendered for offline previews.
        return {}
    def git(*args):
        return subprocess.check_output(['git', '-C', str(source), *args], text=True)
    if git('rev-parse', '--is-shallow-repository').strip() == 'true':
        raise ValueError('Publication dates require a full upstream checkout.')
    remaining = {e['path'].rstrip('/') for e in entries}
    publications = {}
    slugs = {path.rsplit('/', 1)[-1]: path for path in remaining}
    historical_paths = {}
    for old, new in (aliases or {}).items():
        target = slugs[new]
        historical_paths[target.rsplit('/', 1)[0] + '/' + old] = target
    history = git('log', '--first-parent', '--full-history', '--reverse',
                  '--format=%H%x09%ct', sha, '--', 'README.md')
    for line in history.splitlines():
        commit, timestamp = line.split('\t')
        snapshot = git('show', commit + ':README.md')
        for row in snapshot.splitlines():
            if not row.startswith(('|', '- ')):
                continue
            for _, url in LINK.findall(row):
                path = repository_path(url).rstrip('/')
                path = historical_paths.get(path, path)
                if path in remaining:
                    publications[path] = datetime.fromtimestamp(int(timestamp), tz=timezone.utc)
                    remaining.remove(path)
        if not remaining:
            break
    if remaining:
        raise ValueError('Cannot find first listing: ' + ', '.join(sorted(remaining)))
    return publications

def posted_markup(moment):
    if moment is None:
        return ''
    months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
    stamp = f'{moment.day} {months[moment.month-1]} {moment.year}, {moment:%H:%M} UTC'
    return (f'<p class="posted">Posted <time datetime="{moment.isoformat(timespec="seconds")}">'
            f'{stamp}</time></p>')

class Check(HTMLParser):
    def __init__(self):
        super().__init__(); self.refs=[]; self.ids=set()
    def handle_starttag(self, tag, attrs):
        assert tag not in ('iframe','object','embed'), f'Unexpected tag {tag}'
        for key, value in attrs:
            if key == 'id': self.ids.add(value)
            if key in ('href','src') and value: self.refs.append(value)
            assert not key.startswith('on'), f'Unsafe event handler {key}'
    handle_startendtag = handle_starttag

def split_replay(blocks):
    """Keep technical Lean replay separate from the note's reader-first synopsis."""
    synopsis, replay = [], []
    level = None
    for block in blocks:
        if block['t'] == 'Header':
            depth, _, label = block['c']
            if level is not None and depth <= level:
                level = None
            if plain(label).strip().casefold() == 'lean replay':
                level = depth
        (replay if level is not None else synopsis).append(block)
    return synopsis, replay

def build(source, output, base, sha, math=True):
    entries = read_catalogue((source/'README.md').read_text(encoding='utf-8'))
    aliases = catalogue_aliases(source, entries)
    publications = catalogue_publications(source, sha, entries, aliases)
    overview_dir = source/'overview'
    overview_meta = overview_dir/'edition.json'
    overview = (json.loads(overview_meta.read_text(encoding='utf-8'))
                if overview_meta.is_file() and not overview_meta.is_symlink() else None)
    collection_title = overview['title'] if overview else 'SLOP: Solving Small and Large Open Problems'
    authors = overview['authors'] if overview else ['Alexey Kravatskiy', 'Ivan Oseledets']
    if not isinstance(authors, list) or not authors or any(not isinstance(n, str) or len(n.split()) < 2 for n in authors):
        raise ValueError('The overview must list full author names.')
    display_authors = ' and '.join(authors)
    collection_year = calendar_date.fromisoformat(overview['first_published']).year if overview else 2026
    surname_citation = ' and '.join(name.rsplit(None, 1)[1] for name in authors)
    bibtex_authors = ' and '.join(f'{name.rsplit(None, 1)[1]}, {name.rsplit(None, 1)[0]}' for name in authors)
    citation_key = overview.get('citation_key', 'kravatskiy2026slop') if overview else 'kravatskiy2026slop'
    if not re.fullmatch(r'[A-Za-z0-9:-]+', citation_key):
        raise ValueError('Invalid collection citation key.')
    formalization_file = source/'formalization.json'
    formalization = (json.loads(formalization_file.read_text(encoding='utf-8'))
                     if formalization_file.is_file() and not formalization_file.is_symlink() else {})
    if not isinstance(formalization, dict):
        raise ValueError('Expected a map of note slugs to formalization notes.')
    slugs = {e['path'].split('/')[-1] for e in entries}
    for slug, record in formalization.items():
        if (slug not in slugs or not isinstance(record, dict)
                or set(record) - {'inputs', 'hypothesis', 'work'}
                or 'work' not in record
                or any(not isinstance(value, str) or not value.strip() for value in record.values())):
            raise ValueError(f'Invalid formalization note for {slug}')
    lean_status_file = source/'lean-status.json'
    lean_status = (json.loads(lean_status_file.read_text(encoding='utf-8'))
                   if lean_status_file.is_file() and not lean_status_file.is_symlink() else {})
    lean_badge_labels = {
        'mathlib': 'Lean · Mathlib',
        'external': 'Lean · Mathlib + external theorems',
        'end-to-end': 'Lean · End-to-end',
    }
    if not isinstance(lean_status, dict) or any(
            slug not in slugs or not isinstance(tier, str) or tier not in lean_badge_labels
            for slug, tier in lean_status.items()):
        raise ValueError('Invalid full-proof status in lean-status.json.')

    def lean_badge(slug, href):
        tier = lean_status.get(slug)
        if not tier:
            return ''
        label = lean_badge_labels[tier]
        return (f'<a class="lean-badge" data-lean-tier="{tier}" '
                f'href="{ESC(base+href)}#lean-formalization">{ESC(label)}</a>')

    kind_file = source/'result-types.json'
    result_types = (json.loads(kind_file.read_text(encoding='utf-8'))
                    if kind_file.is_file() and not kind_file.is_symlink() else {})
    kinds = {'Proof', 'Refutation', 'Reduction', 'Reformulation', 'Case reduction', 'Proof via reduction', 'Restricted proof', 'Finite verification', 'Example', 'Counterexample', 'Bounds', 'Certified approximation'}
    if not isinstance(result_types, dict) or any(
            key not in slugs or not isinstance(val, str) or val not in kinds
            for key, val in result_types.items()):
        raise ValueError('Invalid result type in result-types.json.')
    scope_file = source/'result-scopes.json'
    result_scopes = (json.loads(scope_file.read_text(encoding='utf-8'))
                     if scope_file.is_file() and not scope_file.is_symlink() else {})
    if not isinstance(result_scopes, dict) or any(
            key not in result_types or not isinstance(val, str) or not val.strip()
            for key, val in result_scopes.items()):
        raise ValueError('Invalid result scope in result-scopes.json.')

    def result_badge(kind):
        label = kind or 'Type pending review'
        return f'<span class="result-kind" aria-label="Result type: {ESC(label)}">{ESC(label)}</span>'

    def classification(slug, *, include_scope=True):
        kind, limit = result_types.get(slug), result_scopes.get(slug)
        label = result_badge(kind)
        if limit and include_scope:
            label += f'<span class="result-limit" aria-label="Scope: {ESC(limit)}">{ESC(limit)}</span>'
        return f'<div class="result-classification">{label}</div>'
    overview_url = base+'overview/'
    default_collection_url = CANONICAL_BASE + ('overview/' if overview else '')
    collection_url = overview.get('url', default_collection_url) if overview else default_collection_url
    if collection_url != default_collection_url:
        raise ValueError('The collection citation must use the canonical overview URL.')
    manifest = {}
    by_path = {}
    for e in entries:
        name = e['path'].split('/')[-1]
        directory = source/e['path']
        for target in [directory, directory/'README.md']:
            if target.is_symlink() or not target.exists():
                raise ValueError(f'Missing source package: {target}')
        mdpath = directory/'README.md'
        pkg = ast(mdpath.read_text(encoding='utf-8'))
        title = next((v['c'][2] for v in pkg['blocks'] if v['t']=='Header'), None)
        if not title: raise ValueError(f'No title in {mdpath}')
        local_proof = next((m for m in ('solution.md','proof.md') if (directory/m).is_file() and not (directory/m).is_symlink()), None)
        pdfs = [p.name for p in sorted(directory.glob('*.pdf')) if p.is_file() and not p.is_symlink()]
        primary = 'through156.pdf' if 'through156.pdf' in pdfs else 'note.pdf' if 'note.pdf' in pdfs else (pdfs[0] if pdfs else None)
        if not primary: raise ValueError(f'No PDF in advertised package {directory}')
        href = f'notes/{name}/'
        e.update(name=name, href=href, raw_title=title, title=plain(title), pkg=pkg,
                 proof=local_proof, pdfs=pdfs, primary=primary)
        pdf_meta_path = directory/'primary-pdf.json'
        pdf_meta = (json.loads(pdf_meta_path.read_text(encoding='utf-8'))
                    if pdf_meta_path.is_file() and not pdf_meta_path.is_symlink() else {})
        if (not isinstance(pdf_meta, dict) or set(pdf_meta) - {'label', 'title'}
                or any(not isinstance(v, str) or not v.strip() for v in pdf_meta.values())):
            raise ValueError(f'Invalid primary PDF metadata in {directory}')
        e['pdf_label'] = pdf_meta.get('label', 'PDF')
        e['pdf_title'] = pdf_meta.get('title', plain(title))
        for key in ('','/README.md'):
            by_path[e['path']+key]=(href,'package-')
        if local_proof: by_path[e['path']+'/'+local_proof]=(href,'proof-')
        for pdf in pdfs: by_path[e['path']+'/'+pdf]=(href+pdf,'')
    def rewrite(obj, location, namespace=''):
        if isinstance(obj, list):
            for node in obj: rewrite(node, location, namespace)
        elif isinstance(obj, dict):
            kind, c = obj.get('t'), obj.get('c')
            if kind in ('Link','Image'):
                u = c[2][0]
                split = urlsplit(u)
                if split.scheme and split.scheme.lower() not in ('https','http','mailto'):
                    c[2][0]='#'
                elif split.netloc and not split.scheme:
                    c[2][0]='#'
                else:
                    p = repository_path(u)
                    if split.scheme or split.netloc:
                        pinned = re.match(r'(?:' + '|'.join(map(re.escape, UPSTREAM_URLS)) + r')/(?:tree|blob)/([0-9a-f]{40})/', u)
                        path = p.rstrip('/') if p and not (pinned and pinned.group(1) != sha) else None
                    elif p:
                        path = posixpath.normpath(posixpath.join(posixpath.dirname(location), p.lstrip('/'))) if not p.startswith('/') else p.lstrip('/')
                    else:
                        path = location
                    if path in by_path:
                        dest, prefix = by_path[path]
                        c[2][0]=base+dest+('#'+prefix+split.fragment if split.fragment else '')
                    elif path is not None and not split.scheme and not split.netloc:
                        if not p and split.fragment:
                            c[2][0]='#'+namespace+split.fragment
                        elif path=='README.md':
                            c[2][0]=base+('#'+split.fragment if split.fragment else '')
                        elif path.startswith('../'):
                            c[2][0]='#'
                        else:
                            folder=(source/path).is_dir() or p.endswith('/')
                            mode='tree' if folder else 'blob'
                            origin=f'https://raw.githubusercontent.com/{UPSTREAM_REPOSITORY}/{sha}/' if kind=='Image' else f'{UPSTREAM}/{mode}/{sha}/'
                            c[2][0]=origin+quote(path, safe='/')+('#'+split.fragment if split.fragment else '')
            if kind=='Header':
                c[0] = min(c[0]+1,6)
                c[1][0] = namespace+c[1][0]
            if kind in ('RawBlock','RawInline'): obj.clear(); obj.update(t='Null')
            else:
                for value in obj.values(): rewrite(value, location, namespace)
        return obj
    def rendered(node, location, namespace=''):
        rewrite(node,location,namespace)
        return pandoc('-f','json','-t','html5','--wrap=none',*(['--mathml'] if math else []),data=json.dumps(node, ensure_ascii=False))
    def md(text, location='README.md', inline=False):
        if not text: return ''
        a=ast(text)
        if inline:
            for n in a['blocks']:
                if n['t']=='Para': n['t']='Plain'
        return rendered(a,location)
    def title_html(e):
        v={'pandoc-api-version':e['pkg']['pandoc-api-version'],'meta':{},
           'blocks':[{'t':'Plain','c':e['raw_title']}]}
        return rendered(v,e['path']+'/README.md').strip()
    style_bytes = Path(__file__).with_name('style.css').read_bytes()
    style_version = hashlib.sha256(style_bytes).hexdigest()[:12]

    def page(label, url, body, meta=''):
        return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width, initial-scale=1">'
          f'<title>{ESC(label)}</title><link rel="canonical" href="{ESC(url)}">'
          f'<link rel="stylesheet" href="{ESC(base)}style.css?v={style_version}">{meta}</head><body>'
          '<a class="skip" href="#content">Skip to content</a><header class="masthead"><div class="wrap">'
          f'<a class="brand" href="{ESC(base)}">Math Not Slop</a><a href="{UPSTREAM}">Repository ↗</a>'
          '</div></header><main id="content" class="wrap">'+body+'</main>'
          '<footer class="wrap">Math Not Slop · '
          f'<a href="{UPSTREAM}/commit/{sha}">Source snapshot</a></footer>'
          f'<script defer src="{ESC(base)}citation.js"></script></body></html>\n')
    def save(p, data):
        f=output/p
        f.parent.mkdir(parents=True,exist_ok=True)
        if isinstance(data,bytes): f.write_bytes(data)
        else: f.write_text(data,encoding='utf-8')
    def citation_section(note=None):
        bibtex = (
            f'@misc{{{citation_key},\n'
            f'  author = {{{bibtex_authors}}},\n'
            '  title  = {' + collection_title.replace('SLOP:', '{SLOP}:', 1) + '},\n'
            f'  year   = {{{collection_year}}},\n'
            f'  url    = {{{collection_url}}}'
        )
        section = ''
        if note:
            title_ast = {'pandoc-api-version': note['pkg']['pandoc-api-version'], 'meta': {},
                         'blocks': [{'t': 'Plain', 'c': note['raw_title']}]}
            latex_title = pandoc('-f', 'json', '-t', 'latex', '--wrap=none',
                                 data=json.dumps(title_ast, ensure_ascii=False))
            latex_title = ' '.join(latex_title.split()).replace('ő', r'{\H{o}}')
            escaped_author = re.sub(r'([&%$#_])', r'\\\1', note['note_author'])
            bibtex += ',\n' + f"  note   = {{``{latex_title}'' by {escaped_author}}}"
            section = (f' “<a href="{ESC(CANONICAL_BASE+note["href"])}">{note["tt"]}</a>,” '
                       f'by {ESC(note["note_author"])}.')
            if note.get('posted_by'):
                section += f' Posted by {ESC(note["posted_by"])}.'
            guidance = ('Cite SLOP as the collection. Give the note title and, when relevant, '
                        'the theorem number in the text. If citing several notes, use one bibliography entry.')
        else:
            example = next((e for e in entries if e['name'] == 'noninduced-oriented-erdos-hajnal'), None)
            guidance = ('Use this entry for the collection. When citing a particular result, '
                        'give the full note title and, where useful, the theorem number in the text.')
            if example:
                guidance += (f' For example: {ESC(surname_citation)} ({collection_year}), “<a href="{ESC(CANONICAL_BASE+example["href"])}">'
                             f'{ESC(example["title"])}</a>,” by {ESC(example.get("note_author", AUTHOR))}.')
        bibtex += '\n}'
        return (
            '<section class="area prose" id="citation" aria-labelledby="citation-title">'
            '<h2 id="citation-title">Citation</h2>'
            f'<p>{ESC(display_authors)}. <cite>{ESC(collection_title)}</cite>. {collection_year}. '
            f'<a href="{ESC(collection_url)}">{ESC(collection_url)}</a>{section}</p>'
            f'<p>{guidance}</p>'
            '<details><summary>BibTeX</summary>'
            '<div class="citation-tools"><button type="button" data-copy-bibtex hidden>Copy BibTeX</button>'
            '<span role="status" data-copy-status></span></div>'
            f'<pre><code id="citation-bibtex">{ESC(bibtex)}</code></pre></details>'
            '</section>'
        )
    config = json.loads(Path(__file__).with_name('catalogue.json').read_text(encoding='utf-8'))
    dependencies = config.get('announced_dependencies', {})
    expected_slugs = slugs | {p['slug'] for p in config.get('preprints', [])}
    if not isinstance(dependencies, dict) or any(
        k not in expected_slugs or not isinstance(v, str) or not v.strip()
        for k, v in dependencies.items()
    ):
        raise ValueError('Invalid announced dependency in catalogue.json.')

    question_years = config.get('question_years', {})
    wikipedia_questions = config.get('wikipedia_questions', {})
    if not isinstance(question_years, dict) or any(
        k not in expected_slugs or not isinstance(v, str)
        or not re.fullmatch(r'(?:18|19|20)\d{2}[A-Za-z0-9 :;,–-]*', v)
        for k, v in question_years.items()
    ):
        raise ValueError('Invalid original-question year in catalogue.json.')
    if not isinstance(wikipedia_questions, dict) or any(
        k not in expected_slugs or not isinstance(v, str)
        or urlsplit(v).scheme != 'https' or urlsplit(v).netloc not in {'en.wikipedia.org', 'de.wikipedia.org'}
        or not urlsplit(v).path.startswith('/wiki/')
        for k, v in wikipedia_questions.items()
    ):
        raise ValueError('Invalid Wikipedia question source in catalogue.json.')
    if not {k for k, v in config['ratings'].items() if v == 5}.issubset(wikipedia_questions):
        raise ValueError('Every five-star entry must have its matching Wikipedia question.')

    def question_suffix(slug, title):
        year = question_years.get(slug)
        if not year or re.search(r'\(' + re.escape(year) + r'(?: Question)?\)', title, re.IGNORECASE):
            return ''
        return f' ({year})'

    def wikipedia_link(slug):
        url = wikipedia_questions.get(slug)
        return f'<a class="question-source" href="{ESC(url)}">Wikipedia question ↗</a>' if url else ''

    def announced_dependency(slug):
        if slug not in dependencies:
            return ''
        return (f'<p class="announced-dependency">{ESC(dependencies[slug])} '
                '<a href="https://www.math.uwaterloo.ca/~mrubinst/alpoge_41_statements/">'
                'Alpöge archive: statements only</a>.</p>')

    for e in entries:
        e['year_suffix'] = question_suffix(e['name'], e['title'])
        e['tt'] = title_html(e) + ESC(e['year_suffix'])
        # Cards show the result without the original question; omit detached yes/no prefixes.
        e['summary_html']=md(re.sub(r'^(?:Yes|No)\.\s+(?=\S)', '', e['summary']))
        e['status_html']=md(e['status'])
        e['problem_html']=md(e['problem'])
        e['problem_plain']=plain(ast(e['problem'])['blocks']) if e['problem'] else ''
        folder=e['path']
        readme_text = (source/folder/'README.md').read_text(encoding='utf-8')
        posted_by = re.search(r'^Posted by ([^\r\n]+)\.[ \t]*$', readme_text, re.M)
        note_author = re.search(r'^Written by ([^\r\n]+)\.[ \t]*$', readme_text, re.M)
        e['posted_by'] = posted_by.group(1).strip() if posted_by else ''
        e['note_author'] = note_author.group(1).strip() if note_author else AUTHOR
        series_credit = f'<p class="byline series-imprint">Part of <a href="{ESC(CANONICAL_BASE)}">{ESC(SERIES_NAME)}</a></p>'
        assistance = re.search(r'^((?:Assisted by|Research led by) [^\r\n]{1,160})\.[ \t]*$', readme_text, re.M)
        dot_credit = (f'<p class="byline">{ESC(assistance.group(1).strip())}</p>'
                      if assistance else '')
        link=base+e['href']
        pdf=link+e['primary']
        origin=f'{UPSTREAM}/tree/{sha}/{folder}/'
        year=YEAR.search(e['date'])
        year=(year.group() if year else (YEAR.search((source/folder/'README.md').read_text(encoding='utf-8')) or [''])[0])
        meta=f'<meta name="citation_title" content="{ESC(e["pdf_title"])}"><meta name="citation_author" content="{ESC(e["note_author"])}">'
        if year: meta+=f'<meta name="citation_publication_date" content="{year}">'
        meta+=f'<meta name="citation_pdf_url" content="{ESC(pdf)}"><meta name="description" content="{ESC(plain(ast(e["summary"] or e["status"])["blocks"]))}">'
        e['pkg']['blocks']=strip_series_imprint([x for i,x in enumerate(e['pkg']['blocks']) if not(i==0 and x['t']=='Header')])
        content = None
        abstract_html = ''
        if e['proof']:
            content=ast((source/folder/e['proof']).read_text(encoding='utf-8'))
            if content['blocks'] and content['blocks'][0]['t']=='Header': content['blocks'].pop(0)
            content['blocks']=strip_repeated_byline(strip_series_imprint(content['blocks']), e['note_author'], bool(e['date']))
            abstract_blocks, content['blocks'] = extract_abstract(content['blocks'])
            if abstract_blocks:
                abstract_doc = dict(content, blocks=abstract_blocks)
                abstract_html = ('<section class="prose" aria-labelledby="note-abstract-title">'
                                 '<h2 id="note-abstract-title">Abstract</h2>'
                                 + rendered(abstract_doc,folder+'/'+e['proof'],'abstract-') + '</section>')
            content['blocks']=keep_ai_usage(content['blocks'], keep_one=True)
        proof_has_ai = bool(content and any(is_ai_usage_heading(x) for x in content['blocks']))
        e['pkg']['blocks']=keep_ai_usage(e['pkg']['blocks'], keep_one=not proof_has_ai)
        e['pkg']['blocks'] = [render_package_facts(block) for block in e['pkg']['blocks']]
        synopsis_blocks, replay_blocks = split_replay(e['pkg']['blocks'])
        source_readme = folder+'/README.md'
        synopsis=rendered(dict(e['pkg'], blocks=synopsis_blocks),source_readme,'package-')
        plan = formalization.get(e['name'])
        lean_scope, lean_appendix = '', ''
        if plan:
            labels = [('hypothesis', 'Open assumption'), ('inputs', 'External inputs to Lean')]
            lean_scope = ''.join(md(f'**{label}.** {plan[key]}', source_readme)
                                 for key, label in labels if key in plan)
        if plan or replay_blocks:
            lean_scope += '<p><a href="#lean-formalization">Lean details after the proof</a></p>'
            if replay_blocks:
                replay_html = rendered(dict(e['pkg'], blocks=replay_blocks),source_readme,'package-')
            else:
                replay_html = '<h2>Lean formalization</h2>' + md(plan['work'],source_readme)
            lean_appendix = '<section class="prose" id="lean-formalization">' + replay_html + '</section>'
        proof=(f'<section id="proof" class="prose"><h2>Proof</h2>'
               f'{rendered(content,folder+"/"+e["proof"],"proof-")}</section>' if content else '')
        status=(f'<section class="scope" aria-label="Scope from the catalogue">{e["status_html"]}</section>'
                if e['status_html'] and not e['support'] else '')
        category=('Supporting example' if e['support'] else e['area'])
        date=f' · {ESC(e["date"])}' if e['date'] else ''
        body=(f'<article class="note research-note"><a class="back" href="{ESC(base)}">← All notes</a>'
              f'<p class="eyebrow">{ESC(category)}</p>{series_credit}<h1>{e["tt"]}</h1>'
              f'<p class="byline">{ESC(e["note_author"])}{date}</p>{dot_credit}{classification(e["name"])}'
              '<nav class="actions" aria-label="Note resources">'
              f'<a class="button" href="{ESC(pdf)}">Read {ESC(e["pdf_label"])}</a>'
              f'<a href="{ESC(origin)}">Commit-pinned source ↗</a>'
              f'{wikipedia_link(e["name"])}<a href="#citation">How to cite</a></nav>'
              f'{abstract_html}{status}'
              + (f'<section class="prose"><h2>Original problem</h2>{e["problem_html"]}</section>' if e['problem_html'] else '')
              + f'<section class="prose"><h2>Result and scope</h2>{synopsis}{announced_dependency(e["name"])}{lean_scope}</section>{proof}{lean_appendix}{citation_section(e)}</article>')
        save(e['href']+'index.html',page(e['title']+e['year_suffix']+' | Math Not Slop',link,body,meta))
        for filename in e['pdfs']:
            data=(source/folder/filename).read_bytes()
            if not data.startswith(b'%PDF-'): raise ValueError(f'Not a PDF: {folder}/{filename}')
            save(e['href']+filename,data)
    def labelled_card_text(html_text, label):
        if not html_text: return ''
        if html_text.startswith('<p>'):
            return html_text.replace('<p>', f'<p><strong>{label}:</strong> ', 1)
        return f'<p><strong>{label}:</strong></p>' + html_text

    ratings = config['ratings']
    if not isinstance(ratings, dict) or any(type(v) is not int or not 1 <= v <= 5 for v in ratings.values()):
        raise ValueError('Significance ratings must be integers between 1 and 5.')
    area_by_name = {}
    records = []

    def area_key(name):
        return re.sub(r'[^a-z0-9]+', '-', name.casefold()).strip('-')

    def record(slug, area, moment, date, title, question, answer, notes, side, search, kind):
        key = area_key(area)
        if not key or (key in area_by_name and area_by_name[key] != area):
            raise ValueError(f'Invalid or duplicate catalogue area key: {area}')
        area_by_name[key] = area
        rating = ratings.get(slug, 0)
        stars = (f'<span class="catalogue-stars" role="img" aria-label="Significance {rating} out of 5">'
                 f'<span aria-hidden="true">{"★"*rating}{"☆"*(5-rating)}</span></span>'
                 if rating else '<span class="catalogue-unrated">Not rated</span>')
        stamp = int(moment.timestamp()) if moment else 0
        records.append((stamp, f'<article id="{ESC(slug)}" class="entry" data-note data-area="{ESC(key)}" '
                        f'data-posted="{stamp}" data-significance="{rating}" data-search="{ESC(search)}">'
                        f'<div class="entry-content"><h3>{title}</h3><div class="catalogue-meta">{result_badge(kind)}{date}'
                        f'<button class="catalogue-topic" type="button" data-card-area="{ESC(key)}" '
                        f'aria-label="Filter by {ESC(area)}">{ESC(area)}</button>{stars}</div>'
                        f'<div class="entry-text">{labelled_card_text(question, "Question")}{labelled_card_text(answer, "Answer")}'
                        +(f'<div class="entry-scope">{notes}</div>' if notes else '')
                        +announced_dependency(slug)+'</div></div>'
                        +f'<div class="entry-side">{side}</div></article>'))

    family_path = source/'result-families.json'
    families = json.loads(family_path.read_text(encoding='utf-8')) if family_path.is_file() else {}
    if not isinstance(families, dict) or any(
            parent not in slugs or not isinstance(children, list) or not children
            or any(not isinstance(child, str) or child not in slugs for child in children)
            for parent, children in families.items()):
        raise ValueError('Invalid catalogue family in result-families.json.')
    nested = [child for children in families.values() for child in children]
    if len(nested) != len(set(nested)) or set(nested) & set(families):
        raise ValueError('Duplicate or circular catalogue family in result-families.json.')
    all_entries = {e['name']: e for e in entries}

    def family_notes(slug):
        children = families.get(slug, ())
        if not children:
            return ''
        items = []
        for child in children:
            e = all_entries[child]
            items.append(f'<li id="{ESC(child)}"><a href="{ESC(base+e["href"])}">{e["tt"]}</a> '
                         f'{result_badge(result_types.get(child))}{e["summary_html"]}</li>')
        label = ('Supporting notes by number of sides' if slug == 'akiyama-nakamura-volume-conjecture' else 'Companion notes')
        return (f'<details class="significance-key result-family"><summary>{label} '
                f'({len(children)})</summary><ul>{"".join(items)}</ul></details>')

    for e in entries:
        slug=e['name']
        if slug in nested:
            continue
        # Supporting examples use their field rather than a result-style label.
        area = 'Probability and statistics' if e['support'] and e['path'].startswith('results/probability-and-statistics/') else e['area']
        moment=publications.get(e['path'].rstrip('/'))
        title=f'<a href="{ESC(base+e["href"])}">{e["tt"]}</a>'
        side=lean_badge(slug,e['href'])+wikipedia_link(slug)
        side+=(f'<a class="pdf-link" href="{ESC(base+e["href"]+e["primary"])}" '
               f'aria-label="Read {ESC(e["pdf_label"])}: {ESC(e["pdf_title"])}">{ESC(e["pdf_label"])} ↗</a>')
        card_scope = (e['status_html'] or (md(result_scopes[slug]) if slug in result_scopes else '')) + family_notes(slug)
        record(slug,area,moment,posted_markup(moment),title,e['problem_html'],e['summary_html'],card_scope,
               side,e['problem_plain'],result_types.get(slug))

    for preprint in config.get('preprints', []):
        slug=preprint['slug']
        if slug in slugs or not all(urlsplit(preprint[k]).scheme == 'https' and urlsplit(preprint[k]).netloc
                                    for k in ('url','pdf', *(['lean'] if 'lean' in preprint else []))):
            raise ValueError(f'Invalid external catalogue entry: {slug}')
        moment=datetime.fromisoformat(preprint['submitted'])
        if moment.utcoffset() != timezone.utc.utcoffset(moment):
            raise ValueError(f'Expected a UTC timestamp: {slug}')
        date=posted_markup(moment).replace('Posted ', 'Submitted to arXiv ', 1)
        kind = preprint.get('kind', 'Reduction')
        tier = preprint.get('lean_tier', 'mathlib')
        if kind not in kinds or tier not in lean_badge_labels:
            raise ValueError(f'Invalid external result type or Lean tier: {slug}')
        label = preprint.get('pdf_label', 'PDF')
        preprint_lean = (f'<a class="lean-badge" data-lean-tier="{ESC(tier)}" '
                         f'href="{ESC(preprint["lean"])}">{ESC(lean_badge_labels[tier])}</a>'
                         if preprint.get('lean') else '')
        preprint_title = preprint['title'] + question_suffix(slug, preprint['title'])
        record(slug,preprint['area'],moment,date,
               f'<a href="{ESC(preprint["url"])}">{ESC(preprint_title)} ↗</a>',
               md(preprint['question']),md(preprint['answer']),md(preprint['scope']),
               preprint_lean+wikipedia_link(slug)+f'<a class="pdf-link" href="{ESC(preprint["pdf"])}">{ESC(label)} ↗</a>',preprint['title'],kind)
    cards=''.join(card for _, card in sorted(records, key=lambda r:r[0], reverse=True))

    overview_link = (f'<p class="byline"><a href="{ESC(overview_url)}">Read the research overview</a></p>'
                     if overview else '')
    if overview:
        pdfname = overview.get('pdf', 'OpenSmallProblems-Overview.pdf')
        previous_pdfs = overview.get('previous_pdfs', [])
        if not isinstance(previous_pdfs, list) or any(not isinstance(p, str) or not re.fullmatch(r'[A-Za-z0-9_-]+\.pdf', p) for p in [pdfname, *previous_pdfs]):
            raise ValueError('Invalid overview PDF name.')
        pdf_file = overview_dir/pdfname
        tex_file = overview_dir/'overview.tex'
        if pdf_file.is_symlink() or tex_file.is_symlink():
            raise ValueError('Overview artifacts must not be symlinks.')
        data = pdf_file.read_bytes()
        if not data.startswith(b'%PDF-') or len(data)>5_000_000:
            raise ValueError('Expected a PDF under 5 MB.')
        for dt in (overview['first_published'],overview['current_version']):
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',dt):
                raise ValueError('Use ISO publication and revision dates.')
        pdfurl = collection_url+pdfname
        meta = f'<meta name="citation_title" content="{ESC(overview["title"])}">'
        meta += ''.join(f'<meta name="citation_author" content="{ESC(name)}">' for name in overview['authors'])
        def date_markup(value):
            d = calendar_date.fromisoformat(value)
            label = f"{d.day} {d.strftime('%B')} {d.year}"
            return f'<time datetime="{ESC(value)}">{ESC(label)}</time>'
        publication_date = overview['first_published'].replace('-','/')
        meta += f'<meta name="citation_publication_date" content="{publication_date}">'
        meta += f'<meta name="citation_pdf_url" content="{ESC(pdfurl)}">'
        examples = {entry['name']:entry for entry in entries}
        notes = ''.join(f'<li><a href="{ESC(base+examples[k]["href"])}" aria-label="{ESC(examples[k]["title"])}">{examples[k]["tt"]}</a></li>'
                        for k in overview['notes'])
        source_url = f'{UPSTREAM}/tree/{sha}/overview'
        version_url = f'{UPSTREAM}/commits/main/overview/{pdfname}'
        tex_path = overview_dir/'overview.tex'
        if tex_path.is_symlink() or not tex_path.is_file():
            raise ValueError('Missing regular overview.tex for Overview web text.')
        abstract_doc, overview_doc = overview_latex_documents(tex_path.read_text(encoding='utf-8'))
        overview_abstract = rendered(abstract_doc, 'overview/overview.tex', 'overview-abstract-')
        overview_text = rendered(overview_doc, 'overview/overview.tex', 'overview-text-')
        overview_body = (
            '<article class="note"><a class="back" href="'+ESC(base)+'">← All notes</a>'
            '<p class="eyebrow">Research overview</p>'
            f'<h1>{ESC(overview["title"])}</h1>'
            f'<p class="byline">{ESC(display_authors)}</p>'
            f'<p class="byline">First edition on {date_markup(overview["first_published"])} · '
            f'Revised on {date_markup(overview["current_version"])}</p>'
            f'<section class="prose" aria-labelledby="abstract-title"><h2 id="abstract-title">Abstract</h2>'
            f'{overview_abstract}</section>'
            '<nav class="actions" aria-label="Overview resources">'
            '<a class="button" href="#overview-text">Read online</a>'
            f'<a href="{ESC(pdfurl)}">Read PDF</a>'
            f'<a href="{ESC(source_url)}">Commit-pinned source ↗</a>'
            f'<a href="{ESC(version_url)}">Version history ↗</a></nav>'
            f'<section class="prose" id="overview-text" aria-label="Full overview text">{overview_text}</section>'
            f'<section class="prose"><h2>Results discussed</h2><ol>{notes}</ol></section>'
            f'{citation_section()}</article>'
        )
        save('overview/index.html',page('SLOP: Small and Large Open Problems',collection_url,overview_body,meta))
        save('overview/'+pdfname,data)
        for filename in previous_pdfs:
            archive = overview_dir/filename
            if archive.is_symlink():
                raise ValueError('Archived overview PDF cannot be a symlink.')
            previous = archive.read_bytes()
            if not previous.startswith(b'%PDF-') or len(previous)>5_000_000:
                raise ValueError('Expected an archived PDF under 5 MB.')
            save('overview/'+filename,previous)
    lean_legend = (
        '<p class="lean-legend"><strong>Lean verification.</strong> '
        '<strong>Lean · Mathlib</strong>: the result is checked without external mathematical inputs. '
        '<strong>Lean · End-to-end</strong>: Lean checks the conclusion without open mathematical premises; '
        'proofs from outside Mathlib are imported as checked Lean code. '
        '<strong>Lean · Mathlib + external theorems</strong>: the reduction is checked, '
        'but the cited results are inputs to this replay. Partial checks are not badged.</p>'
        if lean_status or any(preprint.get('lean') for preprint in config.get('preprints', [])) else ''
    )
    intro=(f'<div class="hero"><p class="eyebrow">Mathematical research notes</p><h1>Math Not Slop</h1>'
           f'<p>{ESC(collection_title)}</p>'
           '<p>Proofs, counterexamples and reductions. Each note states what is proved and what remains open.</p>'
           f'<p class="byline">Directed and curated by {AUTHOR} · {len(records)} entries</p>{overview_link}</div>')
    chips = '<button class="catalogue-tag" type="button" data-filter-area="" aria-pressed="true">All areas</button>'
    for key, label in area_by_name.items():
        chips += (f'<button class="catalogue-tag" type="button" data-filter-area="{ESC(key)}" '
                  f'aria-pressed="false">{ESC(label)}</button>')
    controls = (
        '<div id="catalogue-controls" class="catalogue-controls" hidden>'
        '<div class="catalogue-form"><label for="filter">Search the catalogue'
        '<input id="filter" type="search" placeholder="Search title, result or scope…" autocomplete="off"></label>'
        '<label for="catalogue-order">Sort by<select id="catalogue-order">'
        '<option value="newest">Newest first</option><option value="significance">Significance</option>'
        '</select></label></div>'
        f'<div class="catalogue-control-tags" role="group" aria-label="Filter by mathematical area"><span>Areas</span>{chips}</div>'
        '<details class="significance-key"><summary>How significance is rated</summary>'
        '<p>Subjective editorial scale: 1 supporting or narrowly scoped; 2 substantive but limited; '
        '3 major improvement or substantial open question settled; 4 standout advance; '
        '5 answers the exact question stated on Wikipedia. '
        'Four stars are reserved for standout results, not every complete proof. A related or restricted result does not earn five stars. '
        'Years in titles refer to the question or an identified variant, not the posting date of the note.</p></details>'
        '<p id="count" role="status"></p></div>'
    )
    catalogue_script=Path(__file__).with_name('catalogue.js').read_bytes()
    catalogue_version=hashlib.sha256(catalogue_script).hexdigest()[:12]
    listing=('<section id="catalogue" class="catalogue" aria-labelledby="catalogue-title">'
             '<h2 id="catalogue-title">Results</h2>'
             '<details class="significance-key"><summary>What the result labels mean</summary>'
             '<p><strong>Proof</strong> settles the stated question; <strong>Proof via reduction</strong> does so using an established theorem. '
             '<strong>Restricted proof</strong> covers only the class or range named on the card. '
             '<strong>Refutation</strong> or <strong>Counterexample</strong> shows that the specified claim fails. '
             '<strong>Reduction</strong> gives an implication but does not claim an unconditional solution. '
             '<strong>Bounds</strong>, <strong>Certified approximation</strong>, and <strong>Finite verification</strong> report exactly those kinds of partial progress. '
             'The scope and Lean verification are stated separately.</p></details>'
             '<p id="no-notes" class="catalogue-empty" hidden>No results match these filters.</p>'
             +cards+'</section>')
    save('index.html',page('Math Not Slop | Mathematical research notes',base,
                           intro+controls+listing+lean_legend+citation_section()
                           +f'<script defer src="{ESC(base)}catalogue.js?v={catalogue_version}"></script>'))
    save('catalogue.js',catalogue_script)
    save('citation.js',"const copyBibtex=document.querySelector('[data-copy-bibtex]');\nif(copyBibtex && navigator.clipboard?.writeText){\n  copyBibtex.hidden=false;\n  copyBibtex.addEventListener('click',async()=>{\n    const status=document.querySelector('[data-copy-status]');\n    try {\n      await navigator.clipboard.writeText(document.querySelector('#citation-bibtex').textContent);\n      status.textContent='Copied.';\n    } catch {\n      status.textContent='Copy was blocked. Select and copy the BibTeX below.';\n    }\n  });\n}\n")
    save('style.css',style_bytes)
    save('.nojekyll','')
    save('robots.txt',f'User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n')
    if aliases:
        save('note-redirect.js', "const t=document.querySelector('link[rel=canonical]');"
            "if(t){const u=new URL(t.href);u.search=location.search;u.hash=location.hash;"
            "location.replace(u.href);}")
        by_slug = {e['name']: e for e in entries}
        for old, new in aliases.items():
            note = by_slug[new]
            target = base+note['href']
            alias_dir = f'notes/{old}/'
            body = ('<h1>Note moved</h1><p>This note is now part of '
                    f'<a href="{ESC(target)}">{ESC(note["title"])}</a>.</p>')
            meta = ('<meta name="robots" content="noindex,follow">'
                    f'<meta http-equiv="refresh" content="2;url={ESC(target)}">'
                    f'<script defer src="{ESC(base)}note-redirect.js"></script>')
            save(alias_dir+'index.html',page('Note moved | Math Not Slop',target,body,meta))
            save(alias_dir+'note.pdf',(output/note['href']/note['primary']).read_bytes())
    urls=[base]+([overview_url] if overview else [])+[base+e['href'] for e in entries]
    save('sitemap.xml','<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join('<url><loc>'+xml(u)+'</loc></url>' for u in urls)+'</urlset>\n')
    for p in output.rglob('*.html'):
        parser=Check();parser.feed(p.read_text(encoding='utf-8'))
        manifest[p.relative_to(output).as_posix()]=parser
    count=0
    for p,parser in manifest.items():
        page_url=base+(p[:-10] if p.endswith('index.html') else p)
        for ref in parser.refs:
            u=urljoin(page_url,ref)
            if not u.startswith(base): continue
            s=urlsplit(u)
            rel=unquote(s.path[len(urlsplit(base).path):])
            q=rel+'index.html' if rel=='' or rel.endswith('/') else rel
            if not(output/q).is_file(): raise ValueError(f'{p}: broken internal URL {ref}')
            if s.fragment and q in manifest and unquote(s.fragment) not in manifest[q].ids: raise ValueError(f'{p}: broken anchor {ref}')
            count+=1
    print(f'{len(entries)} published packages; {len(manifest)} HTML pages, {count} internal links checked. Upstream {sha}.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--base-url',default='https://opensmallproblems.github.io/')
    p.add_argument('--source-sha',help='Pinned upstream commit, when no .git is available')
    p.add_argument('--plain-math',action='store_true',help='Emit TeX as readable text instead of native MathML')
    a=p.parse_args()
    base=a.base_url.rstrip('/')+'/'
    uri=urlsplit(base)
    if uri.scheme not in ('http','https') or not uri.netloc or uri.query or uri.fragment:
        p.error('base URL must be an absolute website URL')
    sha=a.source_sha or subprocess.check_output(['git','-C',str(a.source),'rev-parse','HEAD'],text=True).strip()
    if not re.fullmatch(r'[0-9a-f]{40}',sha): p.error('source SHA must be a full Git commit')
    if a.output.resolve()==a.source.resolve() or a.source.resolve() in a.output.resolve().parents:
        p.error('output must be outside the source snapshot')
    build(a.source,a.output,base,sha,not a.plain_math)

if __name__=='__main__': main()
