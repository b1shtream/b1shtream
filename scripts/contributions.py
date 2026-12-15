"""Refresh the public PR card and archive. Run from the repository root."""
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

START, END = '<!-- public-prs:start -->', '<!-- public-prs:end -->'
COLORS = {'open': '#64e7d2', 'merged': '#bf9bff', 'closed': '#ff8799'}
IST = timezone(timedelta(hours=5, minutes=30))


def fetch():
    query = 'author:b1shtream is:pr is:public'
    items = {}
    for page in range(1, 11):
        raw = subprocess.check_output([
            'gh', 'api', '-X', 'GET', 'search/issues', '-f', 'q=' + query,
            '-f', 'sort=updated', '-f', 'order=desc', '-F', 'per_page=100',
            '-F', f'page={page}'])
        result = json.loads(raw)
        if result['incomplete_results']:
            raise RuntimeError('Incomplete GitHub search')
        for item in result['items']:
            items[item['html_url']] = item
        if len(items) == result['total_count'] and items:
            return list(items.values())
        if len(result['items']) < 100:
            break
    raise RuntimeError('Search changed or exceeded 1,000 PRs. Keeping previous snapshot.')


def group(items):
    repos = defaultdict(list)
    for item in sorted(items, key=lambda i: i['updated_at'], reverse=True):
        match = re.fullmatch(r'https://github.com/([\w.-]+/[\w.-]+)/pull/(\d+)', item['html_url'])
        if not match or item['user']['login'].lower() != 'b1shtream':
            raise ValueError('Unexpected PR')
        repo, number = match.groups()
        state = 'merged' if item['pull_request'].get('merged_at') else item['state']
        if state not in COLORS:
            raise ValueError(state)
        repos[repo].append((number, state))
    return repos


def card(repos):
    image = Image.new('RGB', (2000, 840), '#090e1b')
    image.paste(Image.open('assets/helix.png'), (0, 0))
    draw = ImageDraw.Draw(image)

    def label(x, y, value, size, color, style='Arial', width=490):
        root = Path('/System/Library/Fonts/Supplemental')
        if not root.exists():
            root = next(Path('/usr/share/fonts/truetype').rglob('LiberationSans-Regular.ttf')).parent
            style = {'Arial': 'LiberationSans-Regular', 'Arial Bold': 'LiberationSans-Bold',
                     'Courier New Bold': 'LiberationMono-Bold'}[style]
        font = ImageFont.truetype(str(root / (style + '.ttf')), 2 * size)
        while font.getlength(value) > width * 2:
            value = value.rstrip('…')[:-1] + '…'
        draw.text((2*x, 2*y), value, color, font=font, anchor='lm')

    mono = 'Courier New Bold'
    label(470, 43, '@b1shtream  /  OPEN SOURCE', 15, '#71eddd', mono)
    label(468, 92, 'Code in the wild', 43, '#f1f6ff', 'Arial Bold')
    counts = Counter(s for rows in repos.values() for _, s in rows)
    stats = [f'{len(repos)} repos'] + [f'{counts[s]} {s}' for s in ('merged', 'open', 'closed')]
    label(470, 137, '    /    '.join(stats), 16, '#aabbd3')
    for index, (repo, rows) in enumerate(list(repos.items())[:5]):
        y = 192 + index * 45
        draw.line((940, 2*y-46, 1920, 2*y-46), '#263146', 2)
        label(470, y, repo.split('/')[1], 19, '#e7eeff', 'Arial Bold', 196)
        state = rows[0][1]
        numbers = '  '.join('#'+n for n, s in rows[:2] if s == state)
        label(677, y, numbers, 16, '#9aabc5', mono, 162)
        draw.ellipse((1708, 2*y-8, 1724, 2*y+8), fill=COLORS[state])
        label(873, y, state, 16, COLORS[state], mono)
    image.save('assets/code-in-the-wild.png')


def refresh(items):
    repos = group(items)
    archive = []
    for repo, rows in repos.items():
        url = 'https://github.com/' + repo
        links = ', '.join(f'[#{n}]({url}/pull/{n}) {state}' for n, state in rows)
        archive.append(f'| [{repo}]({url}) | {links} |')
    path = Path('README.md')
    original = path.read_text()
    if original.count(START) != 1 or original.count(END) != 1 or original.index(START) > original.index(END):
        raise ValueError('Check README markers')
    before, rest = original.split(START)
    previous, after = rest.split(END)
    date = datetime.now(IST).strftime('%b %d, %Y')
    block = f"""
![Code in the wild — five recently updated public PR repositories](assets/code-in-the-wild.png)

<details>
<summary><strong>All {len(repos)} repositories · {len(items)} pull requests</strong> · Updated {date} · Refreshes every 6 hours</summary>

| Repository | Public pull requests |
| :--- | :--- |
""" + '\n'.join(archive) + '\n\n</details>\n'
    card(repos)
    if re.sub(r'Updated [A-Za-z]+ \d+, \d{4}', 'Updated', previous) != block.replace('Updated '+date, 'Updated'):
        path.write_text(before + START + block + END + after)


if __name__ == '__main__':
    refresh(fetch())
