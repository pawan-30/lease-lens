"""Generate realistic multi-page synthetic CRE lease PDFs for testing and evals."""

from pathlib import Path

import pymupdf

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "sample_leases"

# Standard US Letter page (612 x 792 pts) with comfortable 50pt margins.
PAGE_WIDTH = 612
PAGE_HEIGHT = 792
TEXT_RECT = pymupdf.Rect(50, 50, 545, 750)


def _draw_rent_table(page: pymupdf.Page, top_y: float = 345) -> None:
    """Draw a 5-year rent escalation schedule table so Markdown extraction sees real tables."""
    headers = ["Lease Year", "Monthly Rent", "Annual Rent", "Escalation"]
    rows = [
        ["Year 1 (2026)", "$42,500.00", "$510,000.00", "Base"],
        ["Year 2 (2027)", "$43,775.00", "$525,300.00", "3.0%"],
        ["Year 3 (2028)", "$45,088.25", "$541,059.00", "3.0%"],
        ["Year 4 (2029)", "$46,440.90", "$557,290.80", "3.0%"],
        ["Year 5 (2030)", "$47,834.13", "$574,009.56", "3.0%"],
    ]
    all_rows = [headers, *rows]
    col_widths = [125, 125, 130, 115]
    row_height = 24
    start_x = 50

    page.insert_text(
        (start_x, top_y - 10),
        "RENT ESCALATION SCHEDULE (5-YEAR TERM)",
        fontsize=10,
        fontname="helv",
    )

    for r_idx, row in enumerate(all_rows):
        y0 = top_y + r_idx * row_height
        y1 = y0 + row_height
        x = start_x
        for c_idx, cell in enumerate(row):
            w = col_widths[c_idx]
            rect = pymupdf.Rect(x, y0, x + w, y1)
            page.draw_rect(rect, color=(0.2, 0.2, 0.2), width=0.8)
            page.insert_text(
                (x + 6, y0 + 15),
                cell,
                fontsize=9.5,
                fontname="hebo" if r_idx == 0 else "helv",
            )
            x += w


def _build_pdf(
    output_path: Path,
    pages_text: list[str],
    table_on_page: int | None = None,
) -> None:
    """Write a multi-page PDF and assert that every page fits without clipping."""
    with pymupdf.open() as doc:
        for page_num, content in enumerate(pages_text, start=1):
            page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
            rect = (
                pymupdf.Rect(50, 50, 545, 320)
                if table_on_page == page_num
                else TEXT_RECT
            )
            rc = page.insert_textbox(
                rect,
                content.strip(),
                fontsize=10,
                fontname="helv",
            )
            if rc < 0:
                raise RuntimeError(
                    f"Text overflowed page {page_num} in {output_path.name} (rc={rc})"
                )
            if table_on_page == page_num:
                _draw_rent_table(page, top_y=345)
        doc.save(output_path)


def _build_scanned_pdf(output_path: Path, pages_text: list[str]) -> None:
    """Render pages as raster PNG images so the output PDF has zero embedded text."""
    with pymupdf.open() as text_doc, pymupdf.open() as scanned_doc:
        for page_num, content in enumerate(pages_text, start=1):
            page = text_doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
            rc = page.insert_textbox(
                TEXT_RECT,
                content.strip(),
                fontsize=10.5,
                fontname="helv",
            )
            if rc < 0:
                raise RuntimeError(
                    f"Text overflowed scanned page {page_num} in {output_path.name} (rc={rc})"
                )
            png_bytes = page.get_pixmap(dpi=150).tobytes("png")
            img_page = scanned_doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
            img_page.insert_image(img_page.rect, stream=png_bytes)
        scanned_doc.save(output_path)


SAMPLE_LEASES: dict[str, list[str]] = {
    "01_standard_office_lease.pdf": [
        """COMMERCIAL OFFICE LEASE AGREEMENT
Document ID: CRE-2026-001 (Standard Office Lease)

1. PARTIES AND PREMISES
This Commercial Office Lease Agreement ("Lease") is entered into as of December 15, 2025,
by and between Harborview Commercial Properties LP ("Landlord") and Apex Tech Solutions LLC
("Tenant").

Landlord hereby leases to Tenant, and Tenant hereby leases from Landlord, the premises
commonly known as 450 Market Street, Suite 1200, San Francisco, CA 94105 ("Premises"),
comprising approximately 8,500 rentable square feet ("RSF") on the 12th floor.

2. LEASE TERM
The initial term of this Lease ("Term") shall be sixty (60) full calendar months.
The Lease Commencement Date shall be January 1, 2026 (2026-01-01), and the Lease
Expiration Date shall be December 31, 2030 (2030-12-31), unless earlier terminated in
accordance with the provisions of this Lease.

3. PERMITTED USE
Tenant shall use the Premises solely for general executive, software engineering, and
administrative office purposes consistent with a Class A commercial office building.
""",
        """4. BASE RENT AND ESCALATION
Tenant agrees to pay Landlord Base Monthly Rent in the amount of $42,500.00 per month
($510,000.00 per annum), payable on the first day of each calendar month, increasing by
an Annual Escalation of 3.0% on each anniversary of the Commencement Date.

5. SECURITY DEPOSIT
Upon execution, Tenant shall deliver a cash Security Deposit of $85,000.00, to be
returned within thirty (30) days after lease expiration and surrender of the Premises.

6. OPERATING EXPENSES AND CAM CAP
Tenant shall pay Tenant's Pro Rata Share of Common Area Maintenance ("CAM") expenses.
Controllable CAM expenses are subject to an Annual CAM Cap of 5.0% per lease year.
""",
        """7. RENEWAL OPTION
Provided Tenant is not in uncured material default, Tenant shall have one (1) option to
renew this Lease for an additional term of five (5) years ("Renewal Term") at Fair
Market Rent. To exercise this Renewal Option, Tenant must deliver written notice to
Landlord no later than one hundred eighty (180) days prior to the Expiration Date.

8. INSURANCE AND INDEMNITY
Tenant shall maintain Commercial General Liability insurance with a combined single
limit of not less than $2,000,000 per occurrence naming Landlord as an additional insured.

9. SIGNATURES
LANDLORD: Harborview Commercial Properties LP
By: /s/ Elena Vance, Managing Partner

TENANT: Apex Tech Solutions LLC
By: /s/ Marcus Chen, Chief Financial Officer
""",
    ],
    "02_retail_lease_uncapped_cam.pdf": [
        """RETAIL STOREFRONT LEASE AGREEMENT
Document ID: CRE-2026-002 (High-Risk Retail Lease)

1. PARTIES AND PREMISES
This Retail Storefront Lease Agreement ("Lease") is made between Meridian Retail
Holdings LLC ("Landlord") and BrewCraft Roasters Inc. ("Tenant").

Landlord leases to Tenant the ground-floor retail space located at 210 Peachtree Ave,
Unit B, Atlanta, GA 30303 ("Premises"), containing approximately 3,200 rentable square
feet ("RSF").

2. TERM
The initial Lease Term is thirty-six (36) months, commencing on March 1, 2026
(2026-03-01) and expiring on February 28, 2029 (2029-02-28).

3. BASE RENT AND ESCALATIONS
Tenant shall pay Base Monthly Rent of $14,400.00 per month ($172,800.00 per year).
On each anniversary of the Commencement Date, Base Monthly Rent shall escalate by 4.5%
compounded annually.
""",
        """4. SECURITY DEPOSIT
Tenant shall deposit $28,800.00 with Landlord upon lease execution as security for
Tenant's performance.

5. COMMON AREA MAINTENANCE (CAM) — UNCAPPED PASS-THROUGH
Tenant shall reimburse Landlord monthly for Tenant's proportionate share (18.4%) of
all Common Area Maintenance, property taxes, insurance, capital repairs, and management
fees. THIS LEASE CONTAINS NO CAP ON CAM OR OPERATING EXPENSE INCREASES (UNCAPPED CAM).
Landlord may pass through 100% of actual or estimated expense increases without limit.

6. NO RENEWAL OPTION
Tenant expressly acknowledges that this Lease grants NO OPTION TO RENEW or extend the
Term beyond February 28, 2029. Any continued occupancy shall be a holdover tenancy at
200% of Base Monthly Rent.
""",
        """7. LANDLORD EARLY TERMINATION FOR REDEVELOPMENT
Notwithstanding anything to the contrary in Section 2, Landlord reserves the unilateral
right to terminate this Lease at any time without cause or penalty upon thirty (30)
days' prior written notice to Tenant in connection with any planned property
redevelopment, sale, or repositioning.

8. SIGNATURES
LANDLORD: Meridian Retail Holdings LLC
By: /s/ Derek Sterling, Vice President

TENANT: BrewCraft Roasters Inc.
By: /s/ Priya Nair, Founder & CEO
""",
    ],
    "03_warehouse_lease_math_anomaly.pdf": [
        """INDUSTRIAL WAREHOUSE & DISTRIBUTION LEASE
Document ID: CRE-2026-003 (Audit Trap / Math Mismatch)

1. PARTIES AND PREMISES
This Industrial Lease Agreement is executed between Heartland Industrial Partners LLC
("Landlord") and SwiftLogix Distribution Corp. ("Tenant") for the logistics facility at
7800 Logistics Parkway, Dallas, TX 75241 ("Premises"), totaling 25,000 rentable square
feet ("RSF").

2. LEASE TERM
The Lease Term runs for sixty (60) months from the Commencement Date of June 1, 2026
(2026-06-01) through the Expiration Date of May 31, 2031 (2031-05-31).

3. RENT SCHEDULE (NOTE STATED ANNUAL TOTAL)
Tenant shall pay Base Monthly Rent of $27,500.00 per month, stated herein as an
annual base rent of $310,000.00 per year. Base Monthly Rent shall increase by 3.5%
annually on June 1 of each subsequent lease year.
""",
        """4. SECURITY DEPOSIT & CAM CAP
Tenant shall provide a Security Deposit of $55,000.00 upon signing. Tenant's share of
controllable CAM charges shall be subject to an Annual CAM Cap of 6.0% per year.

5. RENEWAL OPTION (SHORT NOTICE WINDOW)
Tenant holds one (1) option to renew for three (3) years at 105% of then-current Base
Rent, provided Tenant delivers written exercise notice at least forty-five (45) days
prior to the Expiration Date.

6. SIGNATURES
LANDLORD: Heartland Industrial Partners LLC
By: /s/ Robert Kowalski, Director of Asset Management

TENANT: SwiftLogix Distribution Corp.
By: /s/ Ananya Sharma, VP of Operations
""",
    ],
}

SCANNED_LEASE_NAME = "04_scanned_medical_clinic_lease.pdf"
SCANNED_LEASE_PAGES = [
    """MEDICAL OFFICE LEASE SUMMARY SHEET (SCANNED COPY)
Document ID: CRE-2026-004

TENANT:                ClearView Diagnostics Clinic PC
LANDLORD:              Bayside Medical Plaza LLC
PREMISES ADDRESS:      920 Harbor Medical Way, Suite 300, Boston, MA 02116
LEASED AREA:           4,800 RSF (Rentable Square Feet)

COMMENCEMENT DATE:     2026-04-01 (April 1, 2026)
EXPIRATION DATE:       2031-03-31 (March 31, 2031)
LEASE TERM:            60 Months

BASE MONTHLY RENT:     $24,000.00 per month
STATED ANNUAL RENT:    $288,000.00 per year
SECURITY DEPOSIT:      $48,000.00
""",
    """ADDITIONAL COMMERCIAL TERMS (SCANNED PAGE 2)

ANNUAL RENT ESCALATION:  2.5% per lease year on each April 1 anniversary
CAM EXPENSE CAP:         4.0% annual cap on controllable operating expenses

RENEWAL OPTIONS:
Tenant is granted two (2) options to renew for three (3) years each at Fair Market
Rent, subject to delivering at least 120 days' prior written notice before the
then-current Expiration Date.

EXECUTION:
LANDLORD: Bayside Medical Plaza LLC       |  /s/ Dr. Hannah Brooks, Managing Member
TENANT:   ClearView Diagnostics Clinic PC |  /s/ Vikram Patel, Chief Operating Officer
""",
]


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for file_name, pages in SAMPLE_LEASES.items():
        target = OUTPUT_DIR / file_name
        table_page = 2 if file_name == "01_standard_office_lease.pdf" else None
        _build_pdf(target, pages, table_on_page=table_page)
        print(f"Generated {target} ({len(pages)} pages)")

    scanned_target = OUTPUT_DIR / SCANNED_LEASE_NAME
    _build_scanned_pdf(scanned_target, SCANNED_LEASE_PAGES)
    print(f"Generated {scanned_target} ({len(SCANNED_LEASE_PAGES)} scanned pages)")


if __name__ == "__main__":
    main()
