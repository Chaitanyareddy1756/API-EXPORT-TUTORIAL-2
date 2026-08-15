import os
import re
import csv
import io
import smtplib
import requests

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    send_file,
    jsonify,
    send_from_directory
)

from email.message import EmailMessage
from dotenv import load_dotenv
from bs4 import BeautifulSoup


# =========================================================
# ENVIRONMENT
# =========================================================

load_dotenv()


# =========================================================
# FLASK APP
# =========================================================

app = Flask(
    __name__,
    static_folder="static",
    static_url_path="/static",
    template_folder="templates"
)

app.secret_key = os.getenv(
    "FLASK_SECRET_KEY",
    "assignment2-secret-key"
)


# =========================================================
# UPLOAD FOLDER
# =========================================================

UPLOAD_FOLDER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "uploads"
)

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


# =========================================================
# SMTP
# =========================================================

SMTP_HOST = os.getenv(
    "SMTP_HOST",
    "smtp.gmail.com"
)

SMTP_PORT = int(
    os.getenv(
        "SMTP_PORT",
        "587"
    )
)

SMTP_EMAIL = os.getenv(
    "SMTP_EMAIL",
    ""
)

SMTP_PASSWORD = os.getenv(
    "SMTP_PASSWORD",
    ""
)


# =========================================================
# SEARCH API
# =========================================================

SEARCH_API_KEY = os.getenv(
    "SEARCH_API_KEY",
    ""
)


# =========================================================
# DATA
# =========================================================

leads = []

catalog_file = None

campaign_stats = {
    "total": 0,
    "contacted": 0,
    "sent": 0,
    "failed": 0
}


# =========================================================
# DEMO LEADS
# =========================================================

SAMPLE_LEADS = [

    {
        "owner": "John",
        "business_name": "World Trading Company",
        "email": "info@example.com",
        "phone": "+1 555 123 4567",
        "country": "USA",
        "source": "Demo Search",
        "score": 100,
        "contacted": False
    },

    {
        "owner": "David",
        "business_name": "Best Wellness Store",
        "email": "business@example.com",
        "phone": "+1 555 234 5678",
        "country": "USA",
        "source": "Demo Search",
        "score": 95,
        "contacted": False
    },

    {
        "owner": "Robert",
        "business_name": "Global Handicrafts",
        "email": "sales@example.com",
        "phone": "+44 555 345 6789",
        "country": "UK",
        "source": "Demo Search",
        "score": 95,
        "contacted": False
    },

    {
        "owner": "Michael",
        "business_name": "Meditation Supplies",
        "email": "contact@example.com",
        "phone": "+1 555 456 7890",
        "country": "USA",
        "source": "Demo Search",
        "score": 90,
        "contacted": False
    },

    {
        "owner": "James",
        "business_name": "Healing Products Ltd",
        "email": "hello@example.com",
        "phone": "+44 555 567 8901",
        "country": "UK",
        "source": "Demo Search",
        "score": 90,
        "contacted": False
    }

]


# =========================================================
# HOME PAGE
# =========================================================

@app.route("/")
def index():

    campaign_stats["total"] = len(leads)

    campaign_stats["contacted"] = sum(
        1
        for lead in leads
        if lead.get("contacted", False)
    )

    return render_template(
        "index.html",
        leads=leads,
        stats=campaign_stats,
        catalog_file=catalog_file,
        smtp_connected=bool(
            SMTP_EMAIL and SMTP_PASSWORD
        ),
        search_connected=bool(
            SEARCH_API_KEY
        )
    )


# =========================================================
# SEARCH LEADS
# =========================================================

@app.route(
    "/search-leads",
    methods=["POST"]
)
def search_leads():

    global leads

    keyword = request.form.get(
        "keyword",
        ""
    ).strip()

    countries = request.form.get(
        "countries",
        ""
    ).strip()

    seed_urls = request.form.get(
        "seed_urls",
        ""
    ).strip()

    try:

        limit = int(
            request.form.get(
                "limit",
                "5"
            )
        )

    except ValueError:

        limit = 5


    limit = max(
        1,
        min(
            limit,
            50
        )
    )


    if not keyword:

        flash(
            "Please enter search keywords.",
            "error"
        )

        return redirect(
            url_for("index")
        )


    new_leads = []


    # -----------------------------------------------------
    # LIVE SEARCH
    # -----------------------------------------------------

    if SEARCH_API_KEY:

        try:

            response = requests.get(
                "https://serpapi.com/search.json",
                params={
                    "engine": "google",
                    "q": keyword,
                    "api_key": SEARCH_API_KEY,
                    "num": limit
                },
                timeout=15
            )


            if response.ok:

                data = response.json()

                results = data.get(
                    "organic_results",
                    []
                )


                for result in results:

                    if len(new_leads) >= limit:
                        break


                    website = result.get(
                        "link",
                        ""
                    )

                    business_name = result.get(
                        "title",
                        "Business"
                    )


                    email = extract_email(
                        website
                    )


                    if email:

                        new_leads.append({

                            "owner": "-",

                            "business_name":
                                business_name,

                            "email":
                                email,

                            "phone":
                                "-",

                            "country":
                                countries or "-",

                            "source":
                                "Search API",

                            "score":
                                100,

                            "contacted":
                                False

                        })


        except Exception:

            new_leads = []


    # -----------------------------------------------------
    # SEED URLS
    # -----------------------------------------------------

    if seed_urls:

        urls = [
            item.strip()
            for item in seed_urls.split(",")
            if item.strip()
        ]


        for website in urls:

            if len(new_leads) >= limit:
                break


            email = extract_email(
                website
            )


            if email:

                new_leads.append({

                    "owner": "-",

                    "business_name":
                        get_domain_name(
                            website
                        ),

                    "email":
                        email,

                    "phone":
                        "-",

                    "country":
                        countries or "-",

                    "source":
                        "Seed URL",

                    "score":
                        95,

                    "contacted":
                        False

                })


    # -----------------------------------------------------
    # DEMO MODE
    # -----------------------------------------------------

    if not new_leads:

        new_leads = []


        for sample in SAMPLE_LEADS:

            if len(new_leads) >= limit:
                break

            lead = sample.copy()

            lead["source"] = (
                "Demo Search"
            )

            new_leads.append(
                lead
            )


        flash(
            "Demo leads loaded. "
            "Add SEARCH_API_KEY to .env for live search.",
            "info"
        )

    else:

        flash(
            f"{len(new_leads)} leads found successfully.",
            "success"
        )


    leads = new_leads

    campaign_stats["total"] = len(leads)

    campaign_stats["contacted"] = 0

    campaign_stats["sent"] = 0

    campaign_stats["failed"] = 0


    return redirect(
        url_for("index")
    )


# =========================================================
# EXTRACT EMAIL
# =========================================================

def extract_email(url):

    if not url:
        return None


    try:

        if not url.startswith(
            ("http://", "https://")
        ):

            url = "https://" + url


        response = requests.get(
            url,
            timeout=10,
            headers={
                "User-Agent":
                    "Mozilla/5.0"
            }
        )


        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )


        for link in soup.find_all(
            "a",
            href=True
        ):

            href = link["href"]


            if href.lower().startswith(
                "mailto:"
            ):

                email = (
                    href[7:]
                    .split("?")[0]
                    .strip()
                )


                if is_valid_email(
                    email
                ):

                    return email


        emails = re.findall(
            r"[A-Za-z0-9._%+-]+"
            r"@[A-Za-z0-9.-]+\."
            r"[A-Za-z]{2,}",
            response.text
        )


        for email in emails:

            email = email.lower()


            if is_valid_email(
                email
            ):

                if not any(
                    blocked in email
                    for blocked in [
                        "example.com",
                        "example.org",
                        "example.net"
                    ]
                ):

                    return email


    except Exception:

        return None


    return None


# =========================================================
# VALIDATE EMAIL
# =========================================================

def is_valid_email(email):

    pattern = (
        r"^[A-Za-z0-9._%+-]+@"
        r"[A-Za-z0-9.-]+\."
        r"[A-Za-z]{2,}$"
    )

    return bool(
        re.match(
            pattern,
            email
        )
    )


# =========================================================
# GET DOMAIN
# =========================================================

def get_domain_name(url):

    try:

        from urllib.parse import urlparse

        parsed = urlparse(
            url
        )

        return parsed.netloc.replace(
            "www.",
            ""
        )

    except Exception:

        return "Business"


# =========================================================
# UPLOAD CATALOG
# =========================================================

@app.route(
    "/upload-catalog",
    methods=["POST"]
)
def upload_catalog():

    global catalog_file

    file = request.files.get(
        "catalog"
    )


    if not file or not file.filename:

        flash(
            "Please select a PDF file.",
            "error"
        )

        return redirect(
            url_for("index")
        )


    if not file.filename.lower().endswith(
        ".pdf"
    ):

        flash(
            "Only PDF files are allowed.",
            "error"
        )

        return redirect(
            url_for("index")
        )


    filename = "catalog.pdf"


    filepath = os.path.join(
        app.config["UPLOAD_FOLDER"],
        filename
    )


    file.save(
        filepath
    )


    catalog_file = filename


    flash(
        "Catalog PDF uploaded successfully.",
        "success"
    )


    return redirect(
        url_for("index")
    )


# =========================================================
# SHOW UPLOADED FILE
# =========================================================

@app.route(
    "/uploads/<filename>"
)
def uploaded_file(filename):

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename
    )


# =========================================================
# SEND BULK EMAIL
# =========================================================

@app.route(
    "/send-bulk-email",
    methods=["POST"]
)
def send_bulk_email():

    global leads


    subject = request.form.get(
        "subject",
        ""
    ).strip()

    html_template = request.form.get(
        "html_template",
        ""
    ).strip()


    if not leads:

        flash(
            "Search for leads first.",
            "error"
        )

        return redirect(
            url_for("index")
        )


    if not SMTP_EMAIL or not SMTP_PASSWORD:

        flash(
            "Gmail SMTP is not configured.",
            "error"
        )

        return redirect(
            url_for("index")
        )


    sent = 0

    failed = 0


    try:

        server = smtplib.SMTP(
            SMTP_HOST,
            SMTP_PORT,
            timeout=20
        )

        server.starttls()

        server.login(
            SMTP_EMAIL,
            SMTP_PASSWORD
        )


        for lead in leads:

            email = lead.get(
                "email",
                ""
            )


            if not is_valid_email(
                email
            ):

                failed += 1

                continue


            try:

                personalized_html = (
                    html_template
                    .replace(
                        "{ownerName}",
                        lead.get(
                            "owner",
                            "-"
                        )
                    )
                    .replace(
                        "{businessName}",
                        lead.get(
                            "business_name",
                            "Business"
                        )
                    )
                    .replace(
                        "{whatsappNumber}",
                        lead.get(
                            "phone",
                            "-"
                        )
                    )
                    .replace(
                        "{unsubscribeUrl}",
                        "#"
                    )
                )


                message = EmailMessage()


                message["Subject"] = subject

                message["From"] = SMTP_EMAIL

                message["To"] = email


                message.set_content(
                    "Please view this email "
                    "in an HTML compatible email client."
                )


                message.add_alternative(
                    personalized_html,
                    subtype="html"
                )


                # PDF ATTACHMENT

                if catalog_file:

                    pdf_path = os.path.join(
                        app.config["UPLOAD_FOLDER"],
                        catalog_file
                    )


                    if os.path.exists(
                        pdf_path
                    ):

                        with open(
                            pdf_path,
                            "rb"
                        ) as pdf:

                            message.add_attachment(
                                pdf.read(),
                                maintype="application",
                                subtype="pdf",
                                filename="catalog.pdf"
                            )


                server.send_message(
                    message
                )


                lead["contacted"] = True

                sent += 1


            except Exception:

                failed += 1


        server.quit()


    except Exception as error:

        flash(
            f"SMTP connection failed: {error}",
            "error"
        )

        return redirect(
            url_for("index")
        )


    campaign_stats["total"] = len(leads)

    campaign_stats["contacted"] = sum(
        1
        for lead in leads
        if lead.get("contacted")
    )

    campaign_stats["sent"] = sent

    campaign_stats["failed"] = failed


    flash(
        f"Campaign completed. Sent: {sent}, Failed: {failed}",
        "success"
    )


    return redirect(
        url_for("index")
    )


# =========================================================
# SEND SINGLE EMAIL
# =========================================================

@app.route(
    "/send-single/<int:index>",
    methods=["POST"]
)
def send_single(index):

    if index < 0 or index >= len(leads):

        flash(
            "Lead not found.",
            "error"
        )

        return redirect(
            url_for("index")
        )


    subject = request.form.get(
        "subject",
        "Business Opportunity"
    )


    html_template = request.form.get(
        "html_template",
        "<p>Hello {ownerName},</p>"
        "<p>We would like to connect with your business.</p>"
    )


    lead = leads[index]

    email = lead.get(
        "email",
        ""
    )


    if not is_valid_email(email):

        flash(
            "Invalid email address.",
            "error"
        )

        return redirect(
            url_for("index")
        )


    if not SMTP_EMAIL or not SMTP_PASSWORD:

        flash(
            "Gmail SMTP is not configured.",
            "error"
        )

        return redirect(
            url_for("index")
        )


    try:

        personalized_html = (
            html_template
            .replace(
                "{ownerName}",
                lead.get(
                    "owner",
                    "-"
                )
            )
            .replace(
                "{businessName}",
                lead.get(
                    "business_name",
                    "Business"
                )
            )
            .replace(
                "{whatsappNumber}",
                lead.get(
                    "phone",
                    "-"
                )
            )
            .replace(
                "{unsubscribeUrl}",
                "#"
            )
        )


        message = EmailMessage()


        message["Subject"] = subject

        message["From"] = SMTP_EMAIL

        message["To"] = email


        message.set_content(
            "Please view this email "
            "in an HTML compatible email client."
        )


        message.add_alternative(
            personalized_html,
            subtype="html"
        )


        with smtplib.SMTP(
            SMTP_HOST,
            SMTP_PORT
        ) as server:

            server.starttls()

            server.login(
                SMTP_EMAIL,
                SMTP_PASSWORD
            )

            server.send_message(
                message
            )


        lead["contacted"] = True

        campaign_stats["sent"] += 1

        campaign_stats["contacted"] = sum(
            1
            for item in leads
            if item.get("contacted")
        )


        flash(
            f"Email sent to {email}",
            "success"
        )


    except Exception as error:

        campaign_stats["failed"] += 1

        flash(
            f"Email failed: {error}",
            "error"
        )


    return redirect(
        url_for("index")
    )


# =========================================================
# RESET DATABASE
# =========================================================

@app.route(
    "/reset-database",
    methods=["POST"]
)
def reset_database():

    global leads
    global catalog_file


    leads.clear()

    catalog_file = None


    campaign_stats["total"] = 0

    campaign_stats["contacted"] = 0

    campaign_stats["sent"] = 0

    campaign_stats["failed"] = 0


    # Delete uploaded catalog

    pdf_path = os.path.join(
        app.config["UPLOAD_FOLDER"],
        "catalog.pdf"
    )


    if os.path.exists(
        pdf_path
    ):

        try:
            os.remove(
                pdf_path
            )
        except OSError:
            pass


    flash(
        "Database reset successfully.",
        "success"
    )


    return redirect(
        url_for("index")
    )


# =========================================================
# EXPORT CSV
# =========================================================

@app.route(
    "/export-leads"
)
def export_leads():

    output = io.StringIO()

    writer = csv.writer(
        output
    )


    writer.writerow([
        "Owner",
        "Business Name",
        "Email",
        "Phone",
        "Country",
        "Source",
        "Score",
        "Contacted"
    ])


    for lead in leads:

        writer.writerow([
            lead.get("owner", ""),
            lead.get("business_name", ""),
            lead.get("email", ""),
            lead.get("phone", ""),
            lead.get("country", ""),
            lead.get("source", ""),
            lead.get("score", ""),
            lead.get("contacted", False)
        ])


    output.seek(0)


    return send_file(
        io.BytesIO(
            output.getvalue().encode(
                "utf-8"
            )
        ),
        mimetype="text/csv",
        as_attachment=True,
        download_name="email_leads.csv"
    )


# =========================================================
# API - LEADS
# =========================================================

@app.route(
    "/api/leads"
)
def api_leads():

    return jsonify({
        "success": True,
        "count": len(leads),
        "leads": leads
    })


# =========================================================
# API - STATS
# =========================================================

@app.route(
    "/api/stats"
)
def api_stats():

    return jsonify({
        "success": True,
        "stats": campaign_stats
    })


# =========================================================
# HEALTH
# =========================================================

@app.route(
    "/health"
)
def health():

    return jsonify({
        "status": "running",
        "application":
            "Singing Bowl Export Desk",
        "smtp_connected":
            bool(
                SMTP_EMAIL and SMTP_PASSWORD
            ),
        "search_api_connected":
            bool(
                SEARCH_API_KEY
            ),
        "leads":
            len(leads)
    })


# =========================================================
# RUN
# =========================================================

if __name__ == "__main__":

    app.run(
        debug=True,
        host="127.0.0.1",
        port=5000
    )
