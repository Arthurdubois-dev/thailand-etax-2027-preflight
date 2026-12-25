# thailand-etax-2027-preflight (MIT License)

> **Thailand e-Tax 2027 Pro Pack ():** Need Multi-File Batch XML Audit, Bulk CSV-to-ETDA 2.0 XML Converter, sample Thai e-Tax fixtures, and a ready-to-drop GitHub Action CI Pipeline? Download thailand-etax-2027-pro-pack.zip at https://gumroad.com/l/tjnmfu

## 100% Client-Side & XXE-Safe Zero-Dependency Thailand RD / ETDA 2.0 e-Tax Pre-Flight Validator
- **Zero Tax ID / XML Uploads + XXE Guard:** Executes 100% locally in your browser (index.html) or offline Python stdlib CLI (thailand_etax_preflight.py using only xml.etree.ElementTree, re, csv, json, sys, argparse) with strict rejection of <!DOCTYPE> and <!ENTITY> declarations.
- **ETDA 2.0 Schema, 13-Digit Thai Tax ID & 7% VAT / WHT Parity:** Validates 13-digit Thai Tax ID Mod-11 checksums, 5-digit branch codes (00000 Head Office), ETDA document type codes (388, T01, T02, T03, 80, 81), THB currency, 7% VAT calculation parity, and l10n_th_edi_inet / ERPNext XML readiness.

## Live Utility & Quick Start
- Live Browser Simulator: https://arthurdubois-dev.github.io/thailand-etax-2027-preflight/
- Local XML Pre-Flight Audit: python thailand_etax_preflight.py samples/sample_th_etax_valid.xml

## Maintainer Support
- Source Repository (MIT): https://github.com/Arthurdubois-dev/thailand-etax-2027-preflight | Technical Support: arthurdubois.work@gmail.com

