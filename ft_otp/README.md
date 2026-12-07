# ft_otp

Cybersecurity Piscine: time-based one-time passwords (TOTP, RFC 6238) built on
the HOTP algorithm (RFC 4226).

| File / folder | What it is |
|---|---|
| `ft_otp` | The program |
| `requirements.txt` | Python dependencies |
| `manual/` | User manual and test files |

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

`cryptography` is only used to encrypt the key file. The HOTP/TOTP algorithm
is written by hand with `hmac` and `hashlib` from the standard library (no
TOTP library). `qrcode` is only used by the bonus `-q` option.

## 1b. Usage

```sh
./ft_otp -g KEY      # save a hex key (>= 64 chars, or a file) encrypted in ft_otp.key
./ft_otp -k FILE     # print the current one-time password for the stored key
./ft_otp -q [KEY]    # bonus: save KEY (random if omitted) and print a QR code
```

The **bonus `-q`** generates a seed (or takes one like `-g`), stores it
encrypted, and prints an `otpauth://` QR code to the terminal so the key can be
enrolled in Google Authenticator, Authy, etc. The app then shows the same codes
as `./ft_otp -k ft_otp.key`.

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
