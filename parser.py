import re
import io
import pandas as pd
import pdfplumber


CATEGORIES = {
    "Groceries": [
        "waitrose", "sainsbury", "morrisons", "wm morrisons", "tesco", "marks&spencer",
        "m&s food", "co-op", "co op", "aldi", "lidl", "asda", "iceland", "ocado",
        "booths", "nyx*morrisons", "whole foods", "budgens", "spar ", "farm foods",
    ],
    "Eating Out": [
        "subway", "mcdonald", "kfc", "pizza", "burger", "nando", "cafe", "restaurant",
        "pub ", " inn", "golden lion", "chevin inn", "grill", "bistro", "takeaway", "deliveroo", "just eat", "uber eats",
        "greggs", "costa", "starbucks", "pret", "white cross", "sumup *j wilkinson",
        "sumup *functional", "bettystaylo", "menston", "chippy", "indian", "chinese",
        "thai ", "sushi", "wagamama", "wetherspoon", "harvester", "toby", "beefeater",
        "itsu", "leon ", "five guys", "shake shack", "honest burger", "patty",
    ],
    "Transport": [
        "parking", "train", "uber", "bus ", "fuel", "petrol", "esso", "bp ",
        "shell", "national rail", "transpennine", "northern rail", "leeds city parking",
        "air-serv", "taxi", "tfl ", "transport for london", "motoring", "mot ",
        "garage", "tyres", "halfords", "kwik fit", "car wash", "eurostar",
        "avanti", "lner", "crosscountry", "gatwick", "heathrow", "stansted",
        "manchester airport", "leeds bradford",
    ],
    "Subscriptions": [
        "netflix", "spotify", "apple.com", "google play", "google one", "amazon prime",
        "disney", "claude.ai", "dplay", "sky ", "now tv", "paramount", "pnet",
        "sonos", "adobe", "microsoft", "office 365", "icloud", "dropbox",
        "linkedin", "audible", "kindle", "patreon", "youtube premium",
    ],
    "Healthcare & Fitness": [
        "boots", "pharmacy", "dental", "optician", "doctor", "nhs", "lloyds pharm",
        "nuffield", "gym", "fitness", "yoga", "pilates", "sport", "swimming",
        "leisure centre", "physio", "therapist", "counsell", "vision express",
        "specsavers", "glasses", "re-sleep",
    ],
    "Shopping": [
        "amazon", "ebay", "asos", "next ", "john lewis", "johnlewis", "argos",
        "dyson", "book shop", "the book", "waterstones", "zara", "h&m", "primark",
        "tkmaxx", "tk maxx", "selfridges", "harvey nics", "debenhams", "matalan",
        "new look", "river island", "topshop", "gap ", "uniqlo", "ikea", "dunelm",
        "b&q", "homebase", "screwfix", "toolstation", "currys", "pc world",
        "apple store", "samsung", "lps heating",
    ],
    "Housing": [
        "mortgage", "rent", "barclays uk mtge", "woolwich mortgage", "nationwide bs",
        "cheetham jj p rent", "salts estates", "letting", "estate agent",
    ],
    "Car & Finance": [
        "mbfin", "dvla", "vwfs uk", "volkswagen financial", "car finance", "hp payment",
        "american express", "amex", "klarna", "clearpay", "laybuy",
    ],
    "Utilities & Bills": [
        "edf", "british gas", "bg services", "eon ", "npower", "octopus", "bulb", "ovo energy",
        "water", "electricity", "council tax", "leeds city council", "bt ", "bt broadband",
        "virgin media", "ee ", "vodafone", "o2 ", "three ", "sky broadband",
        "talk talk", "plusnet", "nationalbroa", "gocardless",
    ],
    "Insurance": [
        "insurance", "aviva", "axa", "direct line", "admiral", "churchill",
        "hastings", "lloyds insurance", "pet insur", "legal and general",
    ],
    "Charity & Donations": [
        "dogs trust", "rspca", "rspb", "charity", "uk for unhcr", "red cross", "oxfam",
        "cancer research", "british heart", "macmillan", "mind ", "shelter ", "crisis ",
        "smc g gosh", "sumup *charity",
    ],
    "Transfers": [
        "funds transfer", "engel khan", "current2 sto", "standing order current",
    ],
    "Income": [
        "certinia", "salary", "wages", "bacs", " bgc", "payroll", "hmrc",
        "counter credit", "bank giro", "standing order cr",
    ],
    "Holidays & Travel": [
        "hotel", "airbnb", "booking.com", "expedia", "holiday", "travel", "flight",
        "easyjet", "ryanair", "british airways", "ba ", "jet2", "tui ", "virgin atl",
        "trivago", "tripadvisor",
    ],
    "Family & Childcare": [
        "school", "nursery", "childcare", "child", "babysit", "tutor",
    ],
}


def categorise(description: str) -> str:
    desc_lower = description.lower()
    for category, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw in desc_lower:
                return category
    return "Other"


def parse_amount(text: str) -> float | None:
    if not text or not text.strip():
        return None
    cleaned = text.replace("£", "").replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_date(text: str) -> str | None:
    if not text:
        return None
    # Format: "27/02\n/2026" or "27/02/2026"
    cleaned = text.replace("\n", "").replace(" ", "")
    # Handle split format: "27/02" + "/2026" -> "27/02/2026"
    match = re.search(r"(\d{1,2})/(\d{2})/(\d{4})", cleaned)
    if match:
        return f"{match.group(1).zfill(2)}/{match.group(2)}/{match.group(3)}"
    return None


def extract_transactions_from_pdf(file_obj) -> pd.DataFrame:
    rows = []
    with pdfplumber.open(file_obj) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()
            for table in tables:
                for row in table:
                    if not row or len(row) < 4:
                        continue
                    # We expect rows like: [date, description, money_in, money_out, balance]
                    # or [date, description, money_out, balance] (4 cols)
                    if len(row) == 5:
                        date_raw, desc, money_in_raw, money_out_raw, balance_raw = row
                    elif len(row) == 4:
                        date_raw, desc, money_out_raw, balance_raw = row
                        money_in_raw = None
                    else:
                        continue

                    date = parse_date(date_raw)
                    if not date or not desc:
                        continue

                    money_in = parse_amount(money_in_raw) if money_in_raw else None
                    money_out = parse_amount(money_out_raw) if money_out_raw else None
                    balance = parse_amount(balance_raw)

                    # Skip header rows
                    if desc.strip().lower() in ("description", "transaction"):
                        continue

                    # Determine amount: positive = income, negative = spending
                    if money_in and money_in > 0:
                        amount = money_in
                        direction = "In"
                    elif money_out:
                        amount = -abs(money_out)
                        direction = "Out"
                    else:
                        continue

                    # Clean description (remove newlines)
                    clean_desc = " ".join(desc.split())

                    rows.append({
                        "date": date,
                        "description": clean_desc,
                        "amount": amount,
                        "direction": direction,
                        "balance": balance,
                        "category": categorise(clean_desc),
                    })

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df["date"] = pd.to_datetime(df["date"], format="%d/%m/%Y", errors="coerce")
    df = df.dropna(subset=["date"])
    df = df.sort_values("date").reset_index(drop=True)
    return df


def parse_csv(file_obj) -> pd.DataFrame:
    """
    Attempt to parse a generic bank CSV. Tries to detect date, description, and amount columns.
    """
    try:
        df = pd.read_csv(file_obj)
    except Exception:
        return pd.DataFrame()

    df.columns = [c.strip().lower() for c in df.columns]

    # Find date column
    date_col = next((c for c in df.columns if "date" in c), None)
    # Find description column
    desc_col = next((c for c in df.columns if any(k in c for k in ("desc", "detail", "narr", "merchant", "payee", "ref", "transaction"))), None)
    # Find amount columns
    amount_col = next((c for c in df.columns if "amount" in c), None)
    debit_col = next((c for c in df.columns if "debit" in c or "out" in c or "withdrawal" in c), None)
    credit_col = next((c for c in df.columns if "credit" in c or "in" == c or "deposit" in c), None)
    balance_col = next((c for c in df.columns if "balance" in c), None)

    if not date_col or not desc_col:
        return pd.DataFrame()

    rows = []
    for _, row in df.iterrows():
        date = pd.to_datetime(row[date_col], errors="coerce", dayfirst=True)
        if pd.isna(date):
            continue

        desc = str(row[desc_col])

        if amount_col:
            raw = str(row[amount_col]).replace("£", "").replace(",", "").strip()
            try:
                amount = float(raw)
            except ValueError:
                continue
        elif debit_col and credit_col:
            debit = parse_amount(str(row[debit_col]))
            credit = parse_amount(str(row[credit_col]))
            if credit and credit > 0:
                amount = credit
            elif debit and debit > 0:
                amount = -debit
            else:
                continue
        else:
            continue

        balance = parse_amount(str(row[balance_col])) if balance_col else None
        direction = "In" if amount > 0 else "Out"

        rows.append({
            "date": date,
            "description": desc,
            "amount": amount,
            "direction": direction,
            "balance": balance,
            "category": categorise(desc),
        })

    result = pd.DataFrame(rows)
    if not result.empty:
        result = result.sort_values("date").reset_index(drop=True)
    return result


def load_file(uploaded_file) -> pd.DataFrame:
    name = uploaded_file.name.lower()
    if name.endswith(".pdf"):
        return extract_transactions_from_pdf(uploaded_file)
    elif name.endswith(".csv"):
        return parse_csv(uploaded_file)
    elif name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(uploaded_file)
        # Treat like CSV after loading
        buf = io.StringIO(df.to_csv(index=False))
        return parse_csv(buf)
    return pd.DataFrame()
