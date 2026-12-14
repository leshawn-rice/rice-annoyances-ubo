# Rice Annoyance List

[Fanboy's Annoyance List](https://easylist.to/) minus the rules that hide
scroll-to-top buttons. It's rebuilt from Fanboy's list every day.

## Ad blocker support

`annoyances-list.txt` is Fanboy's list with some rules removed, so it should
work in the same blockers: Adblock Plus, AdBlock, uBlock Origin and AdGuard
(the ones EasyList tests with).

The other four files in `lists/` only matter for uBlock Origin. They're
Fanboy's uBO extras, mostly `##+js(...)` scriptlets and `:style()` rules that
Adblock Plus can't use. The main list pulls them in with `!#include`, same as
Fanboy's list.

- uBlock Origin loads them.
- AdGuard follows `!#include` too and supports uBO scriptlets. I haven't
  tested how well it handles these files.
- Adblock Plus and AdBlock ignore `!#include` lines and just use the main list.

## Subscribing

This replaces Fanboy's Annoyance List, so remove or disable that one first.
Then add this URL as a custom filter list:

```
https://raw.githubusercontent.com/leshawn-rice/rice-annoyances-ubo/main/lists/annoyances-list.txt
```

In uBlock Origin: Dashboard → Filter lists → Import.

If your blocker has a built-in list with Fanboy's rules turned on, the
scroll-to-top rules will come back. In uBlock Origin that list is "EasyList –
Other Annoyances" (off by default).

## Files

| File | Built from |
| --- | --- |
| [`annoyances-list.txt`](lists/annoyances-list.txt) | `fanboy-annoyance.txt` |
| [`annoyances-specific-ubo.txt`](lists/annoyances-specific-ubo.txt) | `fanboy_annoyance_specific_uBO.txt` |
| [`social-specific-ubo.txt`](lists/social-specific-ubo.txt) | `fanboy_social_specific_uBO.txt` |
| [`cookie-specific-ubo.txt`](lists/cookie-specific-ubo.txt) | `easylist_cookie_specific_uBO.txt` |
| [`newsletter-specific-ubo.txt`](lists/newsletter-specific-ubo.txt) | `fanboy_newsletter_specific_uBO.txt` |

They all sit in one folder because uBlock Origin won't follow `!#include` to a
file anywhere else.

## Updates

[`update-list.yml`](.github/workflows/update-list.yml) runs at 07:17 UTC every
day, or by hand from the Actions tab. It runs the tests, downloads the five
files from `https://secure.fanboy.co.nz/`, builds and checks the lists, and
commits them as `github-actions[bot]` if they changed.

[`scripts/build_list.py`](scripts/build_list.py) checks the download against
Fanboy's checksum, then removes the "Scroll to top" sections and any other rule
for a back-to-top button, like `##.back-to-top`, `###gotop` or
`/scroll-top.png`. It leaves exception rules alone, and skips share buttons,
pop-ups and cookie notices whose names look similar. It also renames the
sub-lists and fixes the `!#include` lines to match, and sets our own title,
homepage, contact line, license line and checksum.

[`scripts/verify_list.py`](scripts/verify_list.py) fails the run if a file:

- has a line that isn't in Fanboy's version, or has lines out of order
- is missing an `!#include` or `!#if` line
- lost more than 5% of its rules
- still has a scroll-to-top rule
- has a missing or wrong checksum

The build also stops if the download is an error page, Fanboy's checksum is
wrong, or a sub-list was added, removed or renamed upstream. Nothing gets
committed when anything fails.

### Checksums

The `! Checksum:` line is calculated the same way as Fanboy's: MD5 of the file
with `\r` removed, blank lines collapsed and the checksum line left out, in
base64 without the trailing `=`. To check a file:

```bash
python3 -c "import sys; sys.path.insert(0, 'scripts'); import build_list as b; t = open(sys.argv[1], encoding='utf-8').read(); print('OK' if b.stated_checksum(t) == b.checksum(t) else 'MISMATCH')" lists/annoyances-list.txt
```

## Security

- Actions are pinned to commit SHAs. Dependabot updates them, but waits a week
  after each release.
- Workflows have no permissions by default. Only the update job can push, and
  the token is only used in its last step.
- [zizmor](https://docs.zizmor.sh/) checks the workflows on every push and PR.

uBlock Origin doesn't trust lists added by URL, so even a tampered version of
this list couldn't run scripts, rewrite pages or redirect you. It could still
break sites or turn off rules from your other lists. I haven't checked what
other blockers allow.

## Development

Python 3.10+, no other dependencies.

```bash
python3 -m unittest discover -s tests -v
```

To build locally, download the files this prints into `upstream/`:

```bash
python3 scripts/build_list.py --upstream-files
```

then:

```bash
python3 scripts/build_list.py upstream/ built/ && python3 scripts/verify_list.py upstream/ built/
```

## License

Licensing follows the [REUSE](https://reuse.software/) spec. See
[`REUSE.toml`](REUSE.toml) and [`LICENSES/`](LICENSES/).

- [`lists/`](lists/) and [`tests/fixtures/`](tests/fixtures/): adapted from
  Fanboy's Annoyance List by EasyList, under
  [CC BY 3.0](LICENSES/CC-BY-3.0.txt). Attribution and changes are in
  [`NOTICE`](NOTICE). Not affiliated with EasyList or Fanboy.
- Everything else: [MIT](LICENSES/MIT.txt).
