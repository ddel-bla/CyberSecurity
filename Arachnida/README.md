# Arachnida

Cybersecurity Piscine: introductory project to web scraping and metadata.

| File / folder | What it is |
|---|---|
| `spider` | Downloads the images of a website, recursively if asked to |
| `scorpion` | Shows the EXIF and other metadata of images, and can remove it (`-a`) |
| `requirements.txt` | Python dependencies |
| `test_site/` | Local website to test both programs, with the user manual |

## 1. Install

Run every command from the root of the repository.

```sh
pip3 install -r requirements.txt
chmod +x spider scorpion
```

`requests` is used for HTTP requests and `Pillow` to open image files. The
crawling, HTML parsing, metadata display and anonymization logic are written
by hand (no `wget`, no `scrapy`).

## 2. Start the test site

```sh
python3 -m http.server 8000 -d test_site
```

Leave it running and use another terminal for the tests. spider only accepts
`http://` and `https://` URLs, so the site has to be served this way, not
opened as a `file://` page. No internet connection is needed.

## 3. Open the manual

Open <http://localhost:8000/> in a browser. That page explains how to use
`spider` and `scorpion`, lists the expected result of every test and includes
an evaluation checklist. It is also the first page of the test site.

## Restore the test images

```sh
python3 test_site/make_images.py
```

Recreates every image under `test_site/` with its original metadata. Use it if
one of them was modified, for example by `./scorpion -a`.
