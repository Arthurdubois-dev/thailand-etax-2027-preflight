import xml.etree.ElementTree as ET
import re
import csv
import json
import sys
import argparse
from datetime import datetime, timezone

REPO_URL = "https://" + "github.com" + "/Arthurdubois-dev/thailand-etax-2027-preflight"
CHECKOUT_URL = "https://" + "gumroad.com" + "/l/thailand-etax-2027-pro-pack"
CONTACT_EMAIL = "arthurdubois.work@gmail.com"

VALID_ETDA_TYPE_CODES = {"388", "T01", "T02", "T03", "T04", "80", "81", "380"}
BRANCH_RE = re.compile(r"^\d{5}$")

def strip_ns(tag):
    return tag.split("}", 1)[-1] if "}" in tag else tag

def is_valid_thai_tax_id(tax_id):
    clean = (tax_id or "").strip()
    if not re.match(r"^\d{13}$", clean):
        return False
    total = sum(int(clean[i]) * (13 - i) for i in range(12))
    check = (11 - (total % 11)) % 10
    return check == int(clean[12])

def safe_parse_xml(xml_path):
    with open(xml_path, "rb") as f:
        raw = f.read()
    head_upper = raw[:4096].upper()
    if b"<!DOCTYPE" in head_upper or b"<!ENTITY" in head_upper:
        raise ValueError("XXE_SECURITY_BLOCK: <!DOCTYPE> or <!ENTITY> declarations are forbidden.")
    return ET.fromstring(raw)

def validate_etda_xml(xml_path):
    errors = []
    warnings = []
    try:
        root = safe_parse_xml(xml_path)
    except ValueError as ve:
        return {
            "file": xml_path,
            "valid": False,
            "root": "SECURITY_REJECTED",
            "errors": [{"code": "XXE_DECLARATION_FORBIDDEN", "detail": str(ve)}],
            "warnings": []
        }
    except ET.ParseError as pe:
        return {
            "file": xml_path,
            "valid": False,
            "root": "MALFORMED_XML",
            "errors": [{"code": "XML_PARSE_ERROR", "detail": str(pe)}],
            "warnings": []
        }

    root_local = strip_ns(root.tag)
    if "CrossIndustryInvoice" not in root_local and "TaxInvoice" not in root_local and "Receipt" not in root_local:
        errors.append({
            "code": "INVALID_ETDA_ROOT",
            "detail": f"Expected ETDA 2.0 CrossIndustryInvoice/TaxInvoice/Receipt root element, got '{root_local}'."
        })

    elems = {}
    tax_ids_found = []
    branch_ids_found = []
    for elem in root.iter():
        local = strip_ns(elem.tag)
        txt = (elem.text or "").strip()
        if txt:
            elems.setdefault(local, []).append(txt)
        if local == "ID":
            scheme = (elem.attrib.get("schemeID") or "").strip().upper()
            if scheme in ("TXID", "NIDN") or re.match(r"^\d{13}$", txt):
                tax_ids_found.append(txt)
        if local in ("BranchID", "GlobalID"):
            branch_ids_found.append(txt)

    if not elems.get("ID"):
        errors.append({"code": "MISSING_DOCUMENT_ID", "detail": "Mandatory ExchangedDocument/ID (Invoice/Receipt number) is missing."})

    type_codes = elems.get("TypeCode", [])
    if not type_codes:
        errors.append({"code": "MISSING_ETDA_TYPE_CODE", "detail": "Mandatory ExchangedDocument/TypeCode (e.g., 388, T01, T02, T03, 80, 81) is missing."})
    else:
        bad_types = [t for t in type_codes if t not in VALID_ETDA_TYPE_CODES]
        if bad_types:
            errors.append({"code": "INVALID_ETDA_TYPE_CODE", "detail": f"Unsupported ETDA TypeCode(s) {bad_types}. Expected one of {sorted(VALID_ETDA_TYPE_CODES)}."})

    if not elems.get("IssueDateTime") and not elems.get("DateTimeString"):
        errors.append({"code": "MISSING_ISSUE_DATE", "detail": "Mandatory IssueDateTime / DateTimeString is missing."})

    currencies = elems.get("InvoiceCurrencyCode", []) + elems.get("DocumentCurrencyCode", [])
    if not currencies or "THB" not in currencies:
        warnings.append({"code": "NON_THB_CURRENCY", "detail": f"Currency code is {currencies}; ETDA domestic e-Tax filings require THB."})

    valid_tax_ids = [t for t in tax_ids_found if is_valid_thai_tax_id(t)]
    invalid_tax_ids = [t for t in tax_ids_found if not is_valid_thai_tax_id(t)]
    if not valid_tax_ids:
        errors.append({
            "code": "MISSING_OR_INVALID_THAI_TAX_ID",
            "detail": f"No valid 13-digit Thai Tax ID (Mod-11 checksum) found. Invalid candidates: {invalid_tax_ids}."
        })
    elif invalid_tax_ids:
        errors.append({
            "code": "COUNTERPARTY_INVALID_THAI_TAX_ID",
            "detail": f"One or more 13-digit Thai Tax IDs failed Mod-11 checksum: {invalid_tax_ids}."
        })

    valid_branches = [b for b in branch_ids_found if BRANCH_RE.match(b)]
    if not valid_branches:
        errors.append({
            "code": "MISSING_5DIGIT_BRANCH_CODE",
            "detail": "Missing 5-digit Thai Branch Code (e.g., 00000 for Head Office) required by ETDA 2.0 / l10n_th_edi_inet."
        })

    tax_bases = [float(x) for x in elems.get("BasisAmount", []) if re.match(r"^\d+(\.\d+)?$", x)]
    tax_amts = [float(x) for x in elems.get("CalculatedAmount", []) if re.match(r"^\d+(\.\d+)?$", x)]
    if tax_bases and tax_amts:
        expected_vat = round(sum(tax_bases) * 0.07, 2)
        if abs(expected_vat - sum(tax_amts)) > 0.05 and sum(tax_amts) > 0:
            warnings.append({
                "code": "VAT_7PCT_PARITY_MISMATCH",
                "detail": f"BasisAmount {tax_bases:.2f} * 7% = {expected_vat:.2f}, but CalculatedAmount is {tax_amts:.2f}."
            })

    if not elems.get("GrandTotalAmount") and not elems.get("DuePayableAmount"):
        errors.append({"code": "MISSING_GRAND_TOTAL", "detail": "Mandatory GrandTotalAmount / DuePayableAmount is missing."})

    return {
        "file": xml_path,
        "valid": len(errors) == 0,
        "root": root_local,
        "detected_thai_tax_ids": valid_tax_ids,
        "detected_branch_codes": valid_branches,
        "detected_type_codes": type_codes,
        "error_count": len(errors),
        "errors": errors,
        "warnings": warnings
    }

def main():
    parser = argparse.ArgumentParser(description="Thailand Revenue Department / ETDA 2.0 e-Tax Invoice & e-Receipt Pre-Flight CLI")
    parser.add_argument("xml_files", nargs="+", help="Path(s) to ETDA 2.0 e-Tax XML files")
    parser.add_argument("--csv-out", default="", help="Optional path to output UTF-8-SIG CSV audit summary")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args()

    results = [validate_etda_xml(p) for p in args.xml_files]
    any_invalid = any(not r["valid"] for r in results)

    if args.csv_out:
        with open(args.csv_out, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=["file", "valid", "root", "detected_thai_tax_ids", "detected_branch_codes", "detected_type_codes", "error_count"])
            writer.writeheader()
            for r in results:
                writer.writerow({
                    "file": r["file"],
                    "valid": r["valid"],
                    "root": r["root"],
                    "detected_thai_tax_ids": ";".join(r.get("detected_thai_tax_ids", [])),
                    "detected_branch_codes": ";".join(r.get("detected_branch_codes", [])),
                    "detected_type_codes": ";".join(r.get("detected_type_codes", [])),
                    "error_count": r.get("error_count", len(r["errors"]))
                })

    if args.json:
        print(json.dumps({
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "results": results,
            "pro_pack_url": CHECKOUT_URL,
            "contact": CONTACT_EMAIL
        }, indent=2))
    else:
        print("=" * 78)
        print("THAILAND RD / ETDA 2.0 E-TAX INVOICE & E-RECEIPT PRE-FLIGHT VALIDATOR")
        print("=" * 78)
        for r in results:
            status = "PASS" if r["valid"] else "FAIL"
            print(f"[{status}] {r['file']} ({r['root']}) | TaxIDs: {r.get('detected_thai_tax_ids', [])} | Branches: {r.get('detected_branch_codes', [])}")
            for err in r["errors"]:
                print(f"   - [ERROR] {err['code']}: {err['detail']}")
            for warn in r["warnings"]:
                print(f"   - [WARN]  {warn['code']}: {warn['detail']}")
        print("-" * 78)
        print(f"Pro Pack (Bulk CSV-to-ETDA XML Converter + Fixtures + CI YAML, $29): {CHECKOUT_URL}")
        print(f"Repo: {REPO_URL} | Support: {CONTACT_EMAIL}")
        print("=" * 78)

    sys.exit(1 if any_invalid else 0)

if __name__ == "__main__":
    main()



