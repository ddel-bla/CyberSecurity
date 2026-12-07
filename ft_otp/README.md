# ft_otp

Cybersecurity Piscine: time-based one-time passwords (TOTP, RFC 6238) built on
the HOTP algorithm (RFC 4226).

| File / folder | What it is |
|---|---|
| `ft_otp` | The program |
| `requirements.txt` | Python dependencies |
| `manual/` | User manual and test files |

## 1. Install

Run every command from the root of the repository.

```sh
pip3 install -r requirements.txt
chmod +x ft_otp
```

`cryptography` is only used to encrypt the key file. The HOTP/TOTP algorithm
is written by hand with `hmac` and `hashlib` from the standard library (no
TOTP library).

## 2. Install the reference tool

The evaluation compares the passwords of `ft_otp` with `oathtool`.

```sh
sudo apt install oathtool          # Debian / Ubuntu
brew install oath-toolkit          # macOS
```

## 3. Open the manual

Open `manual/index.html` in a browser (double click is enough, no server
needed). It explains how to use `ft_otp`, lists every test case with its
expected result, compares the passwords live and includes an evaluation
checklist.
