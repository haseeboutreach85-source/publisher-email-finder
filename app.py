import io
import re
import time
import socket
import urllib.parse
import urllib.robotparser
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Iterable

import dns.resolver
import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup


APP_TITLE = "Publisher Email Finder"
st.set_page_config(
    page_title=APP_TITLE,
    page_icon="📧",
    layout="wide",
)


def check_password():
    if st.session_state.get("password_correct"):
        return True

    st.title("🔒 Private Access")
    st.write("Enter the password to access Publisher Email Finder.")

    entered_password = st.text_input(
        "Password",
        type="password",
        key="password_input",
    )

    if st.button("Login"):
        correct_password = st.secrets["APP_PASSWORD"]

        if entered_password == correct_password:
            st.session_state["password_correct"] = True
            st.rerun()
        else:
            st.error("Incorrect password.")

    return False


if not check_password():
    st.stop()
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124 Safari/537.36 OutreachContactFinder/1.0"
)

EMAIL_REGEX = re.compile(
    r"(?<![\w.+-])([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,63})(?![\w.-])",
    re.IGNORECASE,
)

OBFUSCATED_PATTERNS = [
    re.compile(
        r"([A-Z0-9._%+-]+)\s*(?:\[|\()?at(?:\]|\))?\s*"
        r"([A-Z0-9.-]+)\s*(?:\[|\()?dot(?:\]|\))?\s*([A-Z]{2,63})",
        re.IGNORECASE,
    ),
    re.compile(
        r"([A-Z0-9._%+-]+)\s*@\s*([A-Z0-9.-]+)\s*\.\s*([A-Z]{2,63})",
        re.IGNORECASE,
    ),
]

PRIORITY_PATHS = [
    "/contact", "/contact-us", "/about", "/about-us", "/write-for-us",
    "/guest-post", "/guest-post-guidelines", "/contribute", "/contributors",
    "/submission-guidelines", "/submissions", "/editorial", "/advertise",
    "/advertising", "/sponsor", "/partnerships", "/collaborate", "/team",
    "/authors",
]

LINK_KEYWORDS = [
    "contact", "about", "write for us", "guest post", "contribute",
    "submission", "editorial", "advertise", "advertising", "sponsor",
    "partnership", "collaborate", "team", "author",
]

EXCLUDED_LOCAL_PARTS = {
    "noreply", "no-reply", "donotreply", "do-not-reply", "privacy", "legal",
    "abuse", "security", "webmaster", "postmaster",
}

PLACEHOLDER_EMAILS = {
    "example@example.com", "name@domain.com", "test@test.com",
    "email@address.com", "yourname@example.com", "user@example.com",
}

CATEGORY_RULES = [
    ("Editorial", ["editor", "editorial", "submissions", "submission", "content"]),
    ("Guest Post", ["guestpost", "guest-post", "writeforus", "contribute", "contributors"]),
    ("Partnership", ["partnership", "partner", "collab", "collaboration", "outreach", "business", "bizdev"]),
    ("Advertising", ["advertise", "advertising", "sponsor", "sponsored", "media", "sales"]),
    ("General", ["hello", "contact", "info", "admin", "office"]),
    ("Support", ["support", "help", "service"]),
]

CATEGORY_SCORE = {
    "Editorial": 100,
    "Guest Post": 95,
    "Partnership": 90,
    "Advertising": 85,
    "Named/Other": 70,
    "General": 60,
    "Support": 35,
}


@dataclass
class EmailRecord:
    domain: str
    email: str
    category: str
    source_url: str
    source_type: str
    mx_status: str
    score: int


def clean_domain(value: str) -> str:
    value = (value or "").strip().lower()
    if not value:
        return ""
    if "://" not in value:
        value = "https://" + value
    parsed = urllib.parse.urlparse(value)
    host = parsed.netloc or parsed.path.split("/")[0]
    host = host.split("@")[-1].split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host.strip(".")


def valid_domain(domain: str) -> bool:
    if not domain or len(domain) > 253 or "." not in domain:
        return False
    labels = domain.split(".")
    return all(
        label and len(label) <= 63
        and not label.startswith("-")
        and not label.endswith("-")
        and re.fullmatch(r"[a-z0-9-]+", label)
        for label in labels
    )


def normalize_email(email: str) -> str:
    return email.strip(" \t\r\n<>[](){}'\",;:").lower()


def extract_emails(text: str) -> set[str]:
    found = {normalize_email(m.group(1)) for m in EMAIL_REGEX.finditer(text or "")}
    for pattern in OBFUSCATED_PATTERNS:
        for match in pattern.finditer(text or ""):
            found.add(f"{match.group(1)}@{match.group(2)}.{match.group(3)}".lower())
    return {e for e in found if is_reasonable_email(e)}


def is_reasonable_email(email: str) -> bool:
    if email in PLACEHOLDER_EMAILS or len(email) > 254:
        return False
    try:
        local, host = email.rsplit("@", 1)
    except ValueError:
        return False
    if not local or not valid_domain(host):
        return False
    if local.lower() in EXCLUDED_LOCAL_PARTS:
        return False
    bad_extensions = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js")
    if email.endswith(bad_extensions):
        return False
    return True


def classify_email(email: str) -> str:
    local = email.split("@", 1)[0].lower().replace(".", "").replace("_", "").replace("-", "")
    for category, keywords in CATEGORY_RULES:
        for keyword in keywords:
            normalized = keyword.replace("-", "").replace("_", "")
            if normalized in local:
                return category
    return "Named/Other"


def get_mx_status(email_domain: str) -> str:
    try:
        answers = dns.resolver.resolve(email_domain, "MX", lifetime=4)
        return "MX Found" if answers else "No MX"
    except Exception:
        return "No MX/Unknown"


def same_or_related_domain(email_domain: str, website_domain: str) -> bool:
    return email_domain == website_domain or email_domain.endswith("." + website_domain)


def calculate_score(email: str, category: str, source_url: str, website_domain: str, mx_status: str) -> int:
    score = CATEGORY_SCORE.get(category, 50)
    email_domain = email.rsplit("@", 1)[1]
    if same_or_related_domain(email_domain, website_domain):
        score += 25
    else:
        score -= 15
    path = urllib.parse.urlparse(source_url).path.lower()
    if "write-for-us" in path or "guest-post" in path or "contribute" in path:
        score += 20
    elif "contact" in path:
        score += 15
    elif "about" in path or "team" in path or "author" in path:
        score += 8
    if mx_status == "MX Found":
        score += 10
    return max(0, min(score, 150))


def robots_allowed(base_url: str, target_url: str) -> bool:
    try:
        robots_url = urllib.parse.urljoin(base_url, "/robots.txt")
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(robots_url)
        rp.read()
        return rp.can_fetch(USER_AGENT, target_url)
    except Exception:
        return True


def fetch(session: requests.Session, url: str, timeout: int = 12):
    try:
        response = session.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        )
        content_type = response.headers.get("content-type", "").lower()
        if response.status_code == 200 and ("text/html" in content_type or not content_type):
            return response
    except requests.RequestException:
        pass
    return None


def discover_links(html: str, current_url: str, website_domain: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    discovered = []
    for a in soup.find_all("a", href=True):
        anchor = " ".join(a.get_text(" ", strip=True).lower().split())
        href = a.get("href", "").strip()
        if not href or href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        absolute = urllib.parse.urljoin(current_url, href)
        parsed = urllib.parse.urlparse(absolute)
        host = clean_domain(absolute)
        if host != website_domain:
            continue
        path_text = parsed.path.lower().replace("-", " ").replace("_", " ")
        if any(keyword in anchor or keyword in path_text for keyword in LINK_KEYWORDS):
            clean_url = urllib.parse.urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))
            discovered.append(clean_url)
    return discovered


def page_source_type(url: str) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    if "write-for-us" in path or "guest-post" in path or "contribute" in path:
        return "Guest Post/Contributor Page"
    if "advert" in path or "sponsor" in path:
        return "Advertising Page"
    if "contact" in path:
        return "Contact Page"
    if "about" in path:
        return "About Page"
    if "team" in path or "author" in path:
        return "Team/Author Page"
    if "partner" in path or "collab" in path:
        return "Partnership Page"
    return "Homepage/Other"


def crawl_domain(domain: str, max_pages: int, delay: float) -> tuple[list[EmailRecord], dict]:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    base_candidates = [f"https://{domain}", f"http://{domain}"]
    homepage_response = None
    base_url = None

    for candidate in base_candidates:
        homepage_response = fetch(session, candidate)
        if homepage_response:
            base_url = homepage_response.url
            break

    if not homepage_response or not base_url:
        return [], {
            "Website Status": "Unreachable/Blocked",
            "Contact Form URL": "",
            "Pages Checked": 0,
        }

    urls = [base_url]
    parsed_base = urllib.parse.urlparse(base_url)
    origin = f"{parsed_base.scheme}://{parsed_base.netloc}"

    for path in PRIORITY_PATHS:
        urls.append(urllib.parse.urljoin(origin, path))

    urls.extend(discover_links(homepage_response.text, homepage_response.url, domain))

    seen = set()
    ordered_urls = []
    for url in urls:
        normalized = url.rstrip("/")
        if normalized not in seen:
            seen.add(normalized)
            ordered_urls.append(url)

    records = []
    contact_form_url = ""
    pages_checked = 0

    for url in ordered_urls[:max_pages]:
        if not robots_allowed(origin, url):
            continue
        response = homepage_response if url.rstrip("/") == base_url.rstrip("/") else fetch(session, url)
        if not response:
            continue

        pages_checked += 1
        soup = BeautifulSoup(response.text, "html.parser")
        text = soup.get_text(" ", strip=True)

        emails = extract_emails(response.text + " " + text)

        for a in soup.find_all("a", href=True):
            href = a.get("href", "")
            if href.lower().startswith("mailto:"):
                raw = href[7:].split("?")[0]
                emails.update(extract_emails(raw))

        if not contact_form_url and soup.find("form"):
            contact_form_url = response.url

        for email in emails:
            category = classify_email(email)
            mx = get_mx_status(email.rsplit("@", 1)[1])
            score = calculate_score(email, category, response.url, domain, mx)
            records.append(
                EmailRecord(
                    domain=domain,
                    email=email,
                    category=category,
                    source_url=response.url,
                    source_type=page_source_type(response.url),
                    mx_status=mx,
                    score=score,
                )
            )

        if delay > 0:
            time.sleep(delay)

    # Deduplicate by email, keeping the highest-scoring source
    best_by_email = {}
    for record in records:
        existing = best_by_email.get(record.email)
        if not existing or record.score > existing.score:
            best_by_email[record.email] = record

    final_records = sorted(best_by_email.values(), key=lambda x: (-x.score, x.email))
    return final_records, {
        "Website Status": "Accessible",
        "Contact Form URL": contact_form_url,
        "Pages Checked": pages_checked,
    }


def parse_uploaded_file(uploaded_file) -> list[str]:
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        df = pd.read_csv(uploaded_file)
    elif name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(uploaded_file)
    else:
        return []

    if df.empty:
        return []

    preferred = [c for c in df.columns if str(c).strip().lower() in {"domain", "website", "url"}]
    column = preferred[0] if preferred else df.columns[0]
    return df[column].dropna().astype(str).tolist()


def make_excel(results_df: pd.DataFrame, all_emails_df: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        results_df.to_excel(writer, sheet_name="Best Contacts", index=False)
        all_emails_df.to_excel(writer, sheet_name="All Emails", index=False)
    output.seek(0)
    return output.getvalue()


st.set_page_config(page_title=APP_TITLE, page_icon="📧", layout="wide")
st.title("📧 Publisher Email Finder")
st.caption("Free local tool for extracting publicly listed publisher and SEO-agency contact emails.")

with st.sidebar:
    st.header("Crawler Settings")
    max_pages = st.slider("Maximum pages per domain", 3, 20, 10)
    delay = st.slider("Delay between page requests (seconds)", 0.0, 3.0, 1.0, 0.5)
    st.info(
        "Start with 10–20 domains. A slower delay is more respectful and reduces website blocking."
    )

uploaded = st.file_uploader("Upload CSV or Excel", type=["csv", "xlsx", "xls"])
pasted = st.text_area(
    "Or paste domains — one per line",
    height=180,
    placeholder="example.com\nseoagency.com\npublisherwebsite.com",
)

domains = []
if uploaded is not None:
    try:
        domains.extend(parse_uploaded_file(uploaded))
    except Exception as exc:
        st.error(f"Could not read the uploaded file: {exc}")

if pasted.strip():
    domains.extend([line.strip() for line in pasted.splitlines() if line.strip()])

cleaned_domains = []
seen_domains = set()
for item in domains:
    domain = clean_domain(item)
    if valid_domain(domain) and domain not in seen_domains:
        seen_domains.add(domain)
        cleaned_domains.append(domain)

if domains:
    st.write(f"Valid unique domains ready: **{len(cleaned_domains)}**")
    invalid_count = len(domains) - len(cleaned_domains)
    if invalid_count:
        st.warning(f"{invalid_count} invalid or duplicate entries were removed.")

start = st.button("Start Email Extraction", type="primary", disabled=not cleaned_domains)

if start:
    progress = st.progress(0)
    status_box = st.empty()
    summary_rows = []
    all_rows = []

    for index, domain in enumerate(cleaned_domains, start=1):
        status_box.write(f"Processing **{domain}** ({index}/{len(cleaned_domains)})")
        records, meta = crawl_domain(domain, max_pages=max_pages, delay=delay)

        if records:
            best = records[0]
            all_email_text = ", ".join(r.email for r in records)
            summary_rows.append({
                "Original Domain": domain,
                "Clean Domain": domain,
                "Website Status": meta["Website Status"],
                "Best Email": best.email,
                "Email Category": best.category,
                "All Emails": all_email_text,
                "Source URL": best.source_url,
                "Source Page Type": best.source_type,
                "Confidence Score": best.score,
                "MX Status": best.mx_status,
                "Contact Form URL": meta["Contact Form URL"],
                "Pages Checked": meta["Pages Checked"],
                "Date Checked": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "Notes": "",
            })
            for r in records:
                all_rows.append({
                    "Domain": r.domain,
                    "Email": r.email,
                    "Category": r.category,
                    "Source URL": r.source_url,
                    "Source Page Type": r.source_type,
                    "MX Status": r.mx_status,
                    "Confidence Score": r.score,
                })
        else:
            summary_rows.append({
                "Original Domain": domain,
                "Clean Domain": domain,
                "Website Status": meta["Website Status"],
                "Best Email": "",
                "Email Category": "",
                "All Emails": "",
                "Source URL": "",
                "Source Page Type": "",
                "Confidence Score": 0,
                "MX Status": "",
                "Contact Form URL": meta["Contact Form URL"],
                "Pages Checked": meta["Pages Checked"],
                "Date Checked": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "Notes": "No public email found",
            })

        progress.progress(index / len(cleaned_domains))

    status_box.success("Extraction completed.")

    results_df = pd.DataFrame(summary_rows)
    all_emails_df = pd.DataFrame(all_rows)

    st.subheader("Best Contacts")
    st.dataframe(results_df, use_container_width=True, hide_index=True)

    found_count = int((results_df["Best Email"] != "").sum())
    c1, c2, c3 = st.columns(3)
    c1.metric("Domains Checked", len(results_df))
    c2.metric("Contacts Found", found_count)
    c3.metric("No Email Found", len(results_df) - found_count)

    excel_bytes = make_excel(results_df, all_emails_df)
    st.download_button(
        "Download Excel Results",
        data=excel_bytes,
        file_name=f"publisher_email_results_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    if not all_emails_df.empty:
        with st.expander("View all extracted emails"):
            st.dataframe(all_emails_df, use_container_width=True, hide_index=True)

st.divider()
st.caption(
    "This tool extracts only publicly displayed website contact information. "
    "Use it responsibly and honor privacy, anti-spam, and opt-out requirements."
)
