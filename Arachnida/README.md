# Arachnida

Cybersecurity Piscine: introductory project to web scraping and metadata.

| File / folder | What it is |
|---|---|
| `spider` | Downloads the images of a website, recursively if asked to |
| `scorpion` | Shows the EXIF and other metadata of images, and can remove it (`-a`) |
| `requirements.txt` | Python dependencies |
| `test_site/` | Local website to test both programs, with the user manual |

## 1. Install

Run every command from the root of the project. The dependencies go in a
virtual environment (`.venv/`), so nothing is installed in the system Python.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
chmod +x spider scorpion
```

Activate it again (`source .venv/bin/activate`) in every new terminal;
`deactivate` leaves it. On Debian / Ubuntu, if the first command fails:
`sudo apt install python3-venv`.

`requests` is used for HTTP requests and `Pillow` to open image files. The
crawling, HTML parsing, metadata display and anonymization logic are written
by hand (no `wget`, no `scrapy`).

## 2. Start the test site

```sh
python3 -m http.server 8000 -d test_site
```

Leave it running and use another terminal for the tests (activate `.venv` there
too). spider only accepts `http://` and `https://` URLs, so the site has to be
served this way, not opened as a `file://` page. No internet connection is needed.

## 3. Open the manual

Open <http://localhost:8000/> in a browser. That page explains how to use
`spider` and `scorpion`, lists the expected result of every test and includes
an evaluation checklist. It is also the first page of the test site.

## Stop and clean up

When you are done, leave the machine as you found it:

```sh
# 1. Stop the test server: Ctrl+C in its terminal. If it was left in the
#    background, find the PID listening on the port and kill it:
ss -ltnp | grep 8000      # shows the PID
kill <PID>                # or, in one step: fuser -k 8000/tcp

# 2. Leave the virtual environment:
deactivate

# 3. Remove the images spider downloaded (they are git-ignored anyway):
rm -rf data/
```

If you anonymized any image under `test_site/` while testing (`./scorpion -a`),
restore them with the command in the next section so the next run starts clean.

## Restore the test images

```sh
python3 test_site/make_images.py     # with .venv active
```

Recreates every image under `test_site/` with its original metadata. Use it if
one of them was modified, for example by `./scorpion -a`.
