# clickadsomni

Click Ads automation tool built on top of the OmniLogin local API (Playwright + PyQt5).

## Requirements

- Python 3.12+
- [OmniLogin](https://omnilogin.com) running locally (`http://localhost:35353`)

## Setup

```bash
pip install -r requirements.txt
python main.py
```

## Build a standalone executable

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name "ClickAdsTool" --clean main.py
```

Windows and macOS builds are also produced automatically by the `Build` GitHub Actions workflow on every push to `main` (see the Actions tab for download artifacts).
