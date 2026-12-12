# PDF configuration

* **WeasyPrint** renders A4 reports from `templates/reports/pdf_internal.html` and `pdf_customer.html`
  (styles in `_pdf_styles.html`: confidential footer, page numbers `Page X of Y`, FlexC branding, Inter font from
  `static/vendor/inter`).
* **pypdf** appends the original PDF resume to the customer report and validates uploads.

## Installing WeasyPrint's native libraries
* **Windows**: install the GTK3/Pango runtime. Easiest: install MSYS2 (https://www.msys2.org), then in the MSYS2 shell
  `pacman -S mingw-w64-ucrt-x86_64-pango`, and add `C:\msys64\ucrt64\bin` to the system PATH (or set
  `WEASYPRINT_DLL_DIRECTORIES=C:\msys64\ucrt64\bin`). Restart the terminal/VS Code. See
  https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#windows.
* **Ubuntu/Debian**: `sudo apt install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b`.
* Verify: `python -c "import weasyprint; print(weasyprint.__version__)"`. The System Administration screen also shows
  the PDF engine status. Without the libraries the app still runs; HTML previews work and PDF buttons show a clear error.

## Behaviour
| Setting (Automation) | Effect |
|---|---|
| Append resume to customer report | appends the current resume (can be toggled per generation) |
| Combined customer PDF | on: one merged PDF; off: the resume is attached as a separate file on email delivery |
| Report link expiry / max downloads | secure-link delivery limits |

* Customer reports are generated **only** from the approved assessment snapshot; editing data afterwards does not change
  them. Internal comments and unapproved feedback never appear in customer reports (covered by automated tests).
* Every generation creates a new version (`GeneratedReport.version`) with SHA-256 and size recorded.
* Reopening an approval marks earlier reports **Invalidated**; they can still be downloaded internally but not delivered.
* Corrupted or password-protected resumes are rejected on upload; if a stored resume later fails to merge, the report is
  generated without it and a note is recorded.

## Customising the report
Edit the HTML templates; data available: `snapshot` (customer) or `data`, `final`, `all_approvals` (internal).
