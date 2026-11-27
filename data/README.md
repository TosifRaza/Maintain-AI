# Official dataset acquisition
UCI: https://archive.ics.uci.edu/dataset/601/ai4i
Dataset DOI: https://doi.org/10.24432/C5HS5C
Download the official ZIP via the dataset page, extract ai4i2020.csv and place it in data/raw/ai4i2020.csv in the development repository. Record the displayed license and attribution (AI4I, Stephan Matzka, UCI). Expected 10,000 records, 14 columns; verify, do not silently assume. Capture SHA-256 with `Get-FileHash data/raw/ai4i2020.csv -Algorithm SHA256` (PowerShell) or `sha256sum data/raw/ai4i2020.csv` (Linux), `shasum -a 256 data/raw/ai4i2020.csv` (macOS). Record hash/date in metadata. Do not download from an unverified mirror or synthesize substitutes. No CSV included: official archive download failed due to DNS/network restrictions in this session.
