# ft_otp

Cybersecurity Piscine: time-based one-time passwords (TOTP, RFC 6238) built on
the HOTP algorithm (RFC 4226).

| File / folder | What it is |
|---|---|
| `ft_otp` | Stores a secret key encrypted (`-g`) and generates its one-time passwords (`-k`); the bonus `-q` prints an enrollment QR |
| `requirements.txt` | Python dependencies |
| `manual/` | User manual, test files and the evaluation checklist |

## 1. Install

Run every command from the root of the project. The dependencies go in a
virtual environment (`.venv/`), so nothing is installed in the system Python.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
chmod +x ft_otp
```

Activate it again (`source .venv/bin/activate`) in every new terminal;
`deactivate` leaves it. On Debian / Ubuntu, if the first command fails:
`sudo apt install python3-venv`.

`cryptography` is only used to encrypt the key file and `qrcode` only by the
bonus `-q`. The HOTP/TOTP algorithm is written by hand with `hmac` and
`hashlib` from the standard library (no TOTP library).

## 2. Open the manual

Open `manual/index.html` in a browser (double-click is enough, no server needed).
That page explains how to use `ft_otp`, lists the expected result of every test,
compares the passwords live, generates the enrollment QR and includes an
evaluation checklist.

## Clean up

Remove the files created while testing (`ft_otp.key` is git-ignored) and leave the
virtual environment:

```sh
rm -f ft_otp.key bad.key key.txt key.hex
deactivate
```
