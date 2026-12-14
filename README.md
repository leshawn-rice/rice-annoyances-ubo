# Rice Annoyance List

A copy of [Fanboy's Annoyance List](https://easylist.to/) for
[uBlock Origin](https://github.com/gorhill/uBlock), with every rule that hides
**scroll-to-top buttons** removed. Everything else (cookie notices, pop-ups,
newsletter prompts, social widgets, chat boxes, ...) is kept as upstream has it.

It is rebuilt from upstream every day, so it stays as current as the original.

## Subscribe

Use this list **in place of** Fanboy's Annoyance List. Your other lists can
stay as they are.

1. In uBlock Origin, open the dashboard and go to **Filter lists**.
2. Turn off or remove Fanboy's Annoyance List.
3. Expand **Import** at the bottom, paste this URL and click
   **Apply changes**:

   ```
   https://raw.githubusercontent.com/leshawn-rice/rice-annoyances-ubo/main/lists/annoyances-list.txt
   ```

The main list pulls in its four uBO-specific sub-lists by itself, the same way
Fanboy's list does, so subscribing to `annoyances-list.txt` is enough.

If you also have uBO's built-in **EasyList – Other Annoyances** turned on, it
adds the scroll-to-top rules back. It's off by default.

## Files

| File | Built from (upstream) |
| --- | --- |
| [`annoyances-list.txt`](lists/annoyances-list.txt) | `fanboy-annoyance.txt` |
| [`annoyances-specific-ubo.txt`](lists/annoyances-specific-ubo.txt) | `fanboy_annoyance_specific_uBO.txt` |
| [`social-specific-ubo.txt`](lists/social-specific-ubo.txt) | `fanboy_social_specific_uBO.txt` |
| [`cookie-specific-ubo.txt`](lists/cookie-specific-ubo.txt) | `easylist_cookie_specific_uBO.txt` |
| [`newsletter-specific-ubo.txt`](lists/newsletter-specific-ubo.txt) | `fanboy_newsletter_specific_uBO.txt` |

uBlock Origin only follows `!#include` to files in the same folder as the list,
so all five files live together in [`lists/`](lists/), and the main list's
`!#include` lines point at them.

## How it's built

[`update-list.yml`](.github/workflows/update-list.yml) runs every day at
07:17 UTC (and on demand from the Actions tab):

1. Runs the unit tests.
2. Downloads the five upstream files from `https://secure.fanboy.co.nz/`
   (HTTPS only).
3. [`scripts/build_list.py`](scripts/build_list.py) checks the main list
   against the checksum Fanboy publishes in it, then:
   - removes the "Scroll to top" sections,
   - removes any other rule that hides a back-to-top button
     (`##.back-to-top`, `###gotop`, `/scroll-top.png`, ...), keeping exception
     rules and rules about share bars, pop-ups, cookie notices and the like,
   - renames the sub-lists and rewrites the `!#include` lines,
   - sets our title, homepage and contact line, adds a license line to each
     sub-list, and writes a fresh checksum into each file.
4. [`scripts/verify_list.py`](scripts/verify_list.py) stops the run if any
   file:
   - has a line that isn't in upstream, or upstream lines out of order,
   - lost an `!#include` / `!#if` directive,
   - had more than 5% of its rules removed,
   - still has a scroll-to-top rule,
   - has a missing or wrong checksum,

   or if the main list includes a file that wasn't built.
5. If anything changed, commits the files as `github-actions[bot]`.

The build also fails, and publishes nothing, if the download looks like an
error page, if upstream's checksum doesn't match, or if upstream adds, removes
or renames a sub-list.

### Checksums

Each file has a `! Checksum:` line, calculated the same way as Fanboy's and
Adblock Plus's: the MD5 of the file with `\r` removed, blank lines collapsed
and the checksum line itself left out, base64 encoded without padding. To
check a file you downloaded:

```bash
python3 -c "import sys; sys.path.insert(0, 'scripts'); import build_list as b; t = open(sys.argv[1], encoding='utf-8').read(); print('OK' if b.stated_checksum(t) == b.checksum(t) else 'MISMATCH')" lists/annoyances-list.txt
```

## Security

The workflows are set up so that a compromised dependency or a stolen token
does as little as possible:

- Actions are pinned to full commit SHAs, and Dependabot proposes updates
  only once a release is a week old.
- Workflows get no permissions by default. Only the update job can write, and
  only its final push step ever sees the token.
- [zizmor](https://docs.zizmor.sh/) audits the workflows on every push and pull
  request.

Even a malicious version of this list would be limited by uBlock Origin: lists
added by URL are untrusted, so they can't run their own scripts, rewrite
responses or redirect to other sites. They could still break sites or switch
off rules from your other lists, so keep an eye on the commit history if you
subscribe.

## Development

Requires Python 3.10 or newer, with no other dependencies.

Run the tests:

```bash
python3 -m unittest discover -s tests -v
```

Build and verify locally (the first command prints the upstream file names to
download into `upstream/`):

```bash
python3 scripts/build_list.py --upstream-files
```

```bash
python3 scripts/build_list.py upstream/ built/ && python3 scripts/verify_list.py upstream/ built/
```

## License

This repository follows the [REUSE](https://reuse.software/) specification:
[`REUSE.toml`](REUSE.toml) says which license covers which files, and the
license texts are in [`LICENSES/`](LICENSES/).

- **Filter lists** ([`lists/`](lists/)) and the sample lists in
  [`tests/fixtures/`](tests/fixtures/): adapted from Fanboy's Annoyance List and
  its sub-lists by EasyList, licensed under
  [CC BY 3.0](LICENSES/CC-BY-3.0.txt), and released under the same license.
  See [`NOTICE`](NOTICE) for the attribution and the changes made. This project
  is not affiliated with EasyList or Fanboy.
- **Everything else** (scripts, tests, workflows, documentation):
  [MIT License](LICENSES/MIT.txt).
