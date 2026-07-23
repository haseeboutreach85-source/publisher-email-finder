PUBLISHER EMAIL FINDER — LOCAL FREE VERSION

WHAT IT DOES
- Accepts pasted domains or CSV/XLSX uploads
- Cleans and removes duplicate domains
- Visits publicly accessible website pages
- Extracts visible and mailto email addresses
- Detects common obfuscated formats such as name [at] domain [dot] com
- Classifies contacts: Editorial, Guest Post, Partnership, Advertising, Named/Other, General, Support
- Prioritizes the best outreach email
- Checks whether the email domain has MX records
- Exports results to Excel

COST
The application itself is free and runs locally.
It does not use Hunter.io, paid search APIs, or paid email-verification APIs.
You only need your normal internet connection and a Windows computer.

REQUIREMENTS
1. Windows 10/11
2. Python 3.10 or newer
   Download Python from the official Python website.
   During installation, tick: "Add Python to PATH"

FIRST-TIME INSTALLATION
1. Extract this folder.
2. Double-click install_and_run.bat
3. Windows may ask for permission.
4. The app will open in your browser.

LATER USE
Double-click run_app.bat

INPUT FORMAT
You can:
- Paste one domain per line
- Upload a CSV with a Domain column
- Upload an Excel file with a Domain column

EXAMPLES
example.com
https://www.example.com/contact
www.example.org

IMPORTANT LIMITATIONS
- It only collects email addresses published publicly on websites.
- It does not guess or invent private email addresses.
- Websites using only contact forms may return no email.
- Some sites block automated requests.
- JavaScript-only pages may not be fully readable in this free first version.
- MX verification confirms the domain can receive email; it does not guarantee that a specific mailbox exists.
- Use results responsibly, comply with applicable anti-spam/privacy rules, and honor opt-outs.

RECOMMENDED START
Test with 10–20 domains first.
Use a delay of 1–2 seconds and a maximum of 10 pages per domain.
