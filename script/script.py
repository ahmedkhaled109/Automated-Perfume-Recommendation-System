import pandas as pd
import pyodbc
import re
import unicodedata
from datetime import datetime
import pytz
import logging
from typing import List
import os
import glob
import shutil
import time

# optional fuzzy
try:
    from rapidfuzz import process, fuzz
    HAS_FUZZY = True
except Exception:
    HAS_FUZZY = False

# ----------------- CONFIG -----------------
CONN_STR = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=.;"
    "DATABASE=make your perfume;"
    "Trusted_Connection=yes;"
)

# Folder where the client will place order files
ORDERS_FOLDER = r"D:\Freelance\make your perfume\orders"
# Archive folder (will be created automatically if it doesn't exist)
ARCHIVE_FOLDER = r"D:\Freelance\make your perfume\orders_processed"

# ensure orders folder exists too (so script doesn't fail on missing folder)
os.makedirs(ORDERS_FOLDER, exist_ok=True)

SHEET_NAME = 0

TZ = pytz.timezone("Africa/Cairo")

COMP_SEPARATORS = [',', '،', ';', '؛', '/', '\\', '|', '\n', '-', ' - ', ' و ', '،']

MIN_SCORE = 1e-6
MAX_RECOMMENDS = 1  # one recommendation

# False = process all orders regardless of their date
# True  = process today's orders only
PROCESS_ONLY_TODAY = False

# New filtering / scoring params (tweak as needed)
MIN_MATCHES = 1                  # minimum number of matching ingredients required (used in strict pass)
MIN_PERFUME_INGREDIENTS = 4     # perfume must have at least this many ingredients (used in strict pass)
MIN_PERFUME_TO_ORDER_RATIO = 0.5 # perfume ingredient count must be at least this * order_ingredients_count (used in strict pass)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# ----------------- INGREDIENTS CACHE -----------------
# Load all components from the database at once for faster processing and better matching
INGREDIENTS_CACHE = None  # dict: {normalized_name: (id, original_name)}
INGREDIENTS_LIST = None   # list of tuples (id, original_name, normalized_name)

# ----------------- HELPERS -----------------
def normalize_text(s: str) -> str:
    """Normalize Arabic/Latin text: remove diacritics, unify forms, lowercase, remove punctuation."""
    if s is None:
        return ""
    s = str(s)
    s = unicodedata.normalize("NFKC", s)
    # remove Arabic diacritics and tatweel
    s = re.sub(r'[\u064B-\u065F\u0610-\u061A\u06D6-\u06ED\u0640]', '', s)
    s = s.lower().strip()
    # replace control whitespace with space
    s = re.sub(r'[\t\r\f\v]+', ' ', s)
    # keep Arabic letters and word chars and numbers, replace others with space
    s = re.sub(r'[^\w\s\u0600-\u06FF]', ' ', s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

def split_components(cell: str) -> List[str]:
    if pd.isna(cell) or cell is None:
        return []
    s = str(cell)
    for sep in COMP_SEPARATORS:
        s = s.replace(sep, ',')
    return [p.strip() for p in s.split(',') if p.strip()]

def normalize_gender(gender: str) -> str:
    """
    Normalize gender values from orders to match DB canonical values.
    """
    if gender is None:
        return ""
    g = normalize_text(str(gender))
    if "للجنسين" in g:
        return "للجنسين"
    if "رجالي" in g or "رجال" in g:
        return "رجالي"
    if "نسائي" in g or "نساء" in g:
        return "نسائي"
    return str(gender).strip()

# ----------------- DB HELPERS -----------------
def get_db_conn():
    return pyodbc.connect(CONN_STR)

def load_ingredients_cache(conn):
    global INGREDIENTS_CACHE, INGREDIENTS_LIST
    if INGREDIENTS_CACHE is not None and INGREDIENTS_LIST is not None:
        return

    cursor = conn.cursor()
    cursor.execute("SELECT [رقم المكون], [اسم المكون] FROM ingredients")
    rows = cursor.fetchall()
    cache = {}
    lst = []
    for r in rows:
        try:
            iid = int(r[0])
        except Exception:
            continue
        orig = str(r[1]) if r[1] is not None else ""
        # clean DB original (remove CR/LF and normalize spaces)
        orig = orig.replace('\r', ' ').replace('\n', ' ').strip()
        orig = re.sub(r'\s+', ' ', orig)
        n = normalize_text(orig)
        if n not in cache:
            cache[n] = (iid, orig)
        lst.append((iid, orig, n))
    INGREDIENTS_CACHE = cache
    INGREDIENTS_LIST = lst
    logging.info(f"Loaded {len(lst)} ingredients into cache.")

def find_ingredient_id(conn, name):
    """
    Try a sequence of match strategies and some heuristics.
    Returns ingredient id or None.
    """
    if name is None or str(name).strip() == "":
        return None

    try:
        load_ingredients_cache(conn)
    except Exception as e:
        logging.warning(f"Failed to load ingredients cache: {e}")

    orig_name = str(name).strip()
    # basic cleaning
    cand = orig_name.replace('\r', ' ').replace('\n', ' ').strip()
    cand = re.sub(r'\(.*?\)', '', cand)  # remove parenthetical text
    cand = re.sub(r'[\"`«»“”]', '', cand)
    cand = re.sub(r'\s+', ' ', cand).strip()

    nname = normalize_text(cand)

    # 1) exact normalized match
    if INGREDIENTS_CACHE is not None and nname in INGREDIENTS_CACHE:
        return int(INGREDIENTS_CACHE[nname][0])

    # 2) contains match (nname inside db normalized or vice versa)
    if INGREDIENTS_LIST is not None:
        for iid, orig, n_orig in INGREDIENTS_LIST:
            if not nname:
                continue
            if nname in n_orig or n_orig in nname:
                return int(iid)

    # 3) fuzzy (if available) with a lowered threshold to increase recall
    if HAS_FUZZY and INGREDIENTS_LIST:
        try:
            names = [t[2] for t in INGREDIENTS_LIST]
            best = process.extractOne(nname, names, scorer=fuzz.ratio)
            if best and best[1] >= 80:  # lowered from 90 to 80 for better recall
                idx = best[2]
                return int(INGREDIENTS_LIST[idx][0])
        except Exception as e:
            logging.debug(f"Fuzzy match failed: {e}")

    # 4) heuristic: remove common words like 'دهن', 'زيت', 'مركز' prefixes then try
    for token in ['دهن العطر', 'دهن', 'زيت العطر', 'زيت', 'مركز', 'زيو', 'عطر']:
        if cand.startswith(token + ' '):
            try_name = cand[len(token):].strip()
            if try_name:
                n_try = normalize_text(try_name)
                if INGREDIENTS_CACHE and n_try in INGREDIENTS_CACHE:
                    return int(INGREDIENTS_CACHE[n_try][0])
                if INGREDIENTS_LIST:
                    for iid, orig, n_orig in INGREDIENTS_LIST:
                        if n_try in n_orig or n_orig in n_try:
                            return int(iid)

    # 5) try first two tokens or first token
    toks = cand.split()
    for take in (2, 1):
        if len(toks) >= take:
            part = ' '.join(toks[:take])
            n_part = normalize_text(part)
            if INGREDIENTS_CACHE and n_part in INGREDIENTS_CACHE:
                return int(INGREDIENTS_CACHE[n_part][0])
            if INGREDIENTS_LIST:
                for iid, orig, n_orig in INGREDIENTS_LIST:
                    if n_part in n_orig or n_orig in n_part:
                        return int(iid)

    # 6) fallback to SQL LIKE on original name
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT [رقم المكون] FROM ingredients WHERE [اسم المكون] LIKE ?", f"%{orig_name}%")
        row = cursor.fetchone()
        if row:
            return int(row[0])
    except Exception:
        pass

    # log and fuzzy suggestions
    logging.warning(f"مكون '{orig_name}' (normalized: '{nname}') لم يطابق أي مكون في الـ DB.")
    if HAS_FUZZY and INGREDIENTS_LIST:
        try:
            names = [t[2] for t in INGREDIENTS_LIST]
            top = process.extract(nname, names, scorer=fuzz.ratio, limit=5)
            suggestions = [(score, INGREDIENTS_LIST[idx][2]) for match, score, idx in top]
            logging.info(f"اقتراحات fuzzy للمكون '{orig_name}' (normalized): {suggestions}")
        except Exception:
            pass

    return None

def get_perfume_candidates(conn, purpose, gender):
    cursor = conn.cursor()
    # 1) try match both purpose and gender (consider unisex perfumes too)
    try:
        cursor.execute(
            "SELECT SKU FROM perfumes WHERE [مناسبة العطر] = ? AND ([الجنس] = ? OR [الجنس] = N'للجنسين')",
            purpose, gender
        )
        rows = cursor.fetchall()
        if rows:
            return [int(r[0]) for r in rows]
    except Exception:
        pass

    # 2) fallback: match purpose only
    try:
        cursor.execute(
            "SELECT SKU FROM perfumes WHERE [مناسبة العطر] = ?",
            purpose
        )
        rows = cursor.fetchall()
        if rows:
            return [int(r[0]) for r in rows]
    except Exception:
        pass

    # 3) fallback: match gender only (include unisex)
    try:
        cursor.execute(
            "SELECT SKU FROM perfumes WHERE ([الجنس] = ? OR [الجنس] = N'للجنسين')",
            gender
        )
        rows = cursor.fetchall()
        if rows:
            return [int(r[0]) for r in rows]
    except Exception:
        pass

    # 4) final fallback: all perfumes
    cursor.execute("SELECT SKU FROM perfumes")
    return [int(r[0]) for r in cursor.fetchall()]

def get_perfume_ingredient_ids(conn, sku):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT [رقم المكون] FROM perfumes_ingredients WHERE SKU = ?",
        sku
    )
    return [int(r[0]) for r in cursor.fetchall()]

def insert_customer_if_not_exists(conn, phone, name, city):
    cursor = conn.cursor()
    if phone is None or str(phone).strip() == "":
        logging.warning("Missing phone for customer; skipping customer insert/check.")
        return
    cursor.execute("SELECT 1 FROM customers WHERE [الجوال] = ?", phone)
    if cursor.fetchone():
        return
    cursor.execute(
        "INSERT INTO customers ([اسم العميل], [الجوال], [المدينة]) VALUES (?, ?, ?)",
        name, phone, city
    )
    conn.commit()

def insert_order_and_get_created_id(conn, order, file_name):
    """
    Insert order and return Created ID.
    Note: orders table must have a column [file_name] NVARCHAR(...) added beforehand.
    """
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO orders
        ([رقم الطلب], [تاريخ الطلب], [اسم العميل], [الجوال], [المدينة],
         [مناسبة العطر], [الجنس], [المكونات], [التركيز], [الاسم على الزجاجة], [file_name])
        OUTPUT INSERTED.[Created ID]
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        order.get("رقم الطلب"),
        order.get("تاريخ الطلب"),
        order.get("اسم العميل"),
        order.get("الجوال"),
        order.get("المدينة"),
        order.get("مناسبة العطر"),
        order.get("الجنس"),
        order.get("المكونات"),
        order.get("التركيز"),
        order.get("الاسم على الزجاجة"),
        file_name
    )
    created_id = cursor.fetchone()[0]
    conn.commit()
    return int(created_id)

def insert_order_ingredient(conn, created_id, order_number, ingredient_id):
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT 1 FROM orders_ingredients WHERE [Created ID]=? AND [رقم المكون]=?", created_id, ingredient_id)
        if cursor.fetchone():
            logging.debug(f"orders_ingredients: (Created ID={created_id}, ingredient={ingredient_id}) already exists, skipping insert.")
            return
        cursor.execute(
            "INSERT INTO orders_ingredients ([Created ID], [رقم الطلب], [رقم المكون]) VALUES (?, ?, ?)",
            created_id, order_number, ingredient_id
        )
        conn.commit()
    except Exception as e:
        logging.warning(f"orders_ingredients insert warning: {e}")
        conn.rollback()

def insert_final(conn, created_id, sku, score):
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO final ([Created ID], [SKU], [score]) VALUES (?, ?, ?)",
        created_id, int(sku), float(score)
    )
    conn.commit()

# ----------------- processed_files helpers -----------------
def is_file_processed(conn, file_name):
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM processed_files WHERE [file_name]=?", file_name)
    return cursor.fetchone() is not None

def mark_file_processed(conn, file_name, num_orders=None, status='Processed', remarks=None):
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO processed_files ([file_name], [processed_date]) VALUES (?, GETDATE())", file_name)
        conn.commit()
    except Exception as e:
        logging.debug(f"mark_file_processed warning (may be duplicate): {e}")
        conn.rollback()

# ----------------- FILE / ORDERS PROCESSING -----------------
def get_order_files(folder):
    pattern = os.path.join(folder, "*.xlsx")
    return sorted(glob.glob(pattern))

def get_unprocessed_files(folder, conn):
    files = get_order_files(folder)
    unprocessed = []
    for f in files:
        name = os.path.basename(f)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM processed_files WHERE [file_name]=?", name)
            if cursor.fetchone():
                logging.debug(f"Skipping already-processed file: {name}")
                continue
            unprocessed.append(f)
        except Exception as e:
            logging.warning(f"Error checking processed_files for {name}: {e} -- assuming unprocessed.")
            unprocessed.append(f)
    return unprocessed

def process_order_file(conn, full_path):
    file_name = os.path.basename(full_path)
    logging.info(f"Processing file: {file_name}")

    # read excel
    try:
        df = pd.read_excel(full_path, sheet_name=SHEET_NAME, dtype=str)
    except Exception as e:
        logging.warning(f"Failed to read {file_name}: {e}")
        return 0

    df.columns = [c.strip() for c in df.columns]
    if df.empty:
        logging.info(f"No orders in file {file_name}.")
        return 0

    # detect ingredients column dynamically (fallback to 'المكونات')
    possible_ing_cols = [c for c in df.columns if c and "مكون" in str(c)]
    ING_COL = possible_ing_cols[0] if possible_ing_cols else ("المكونات" if "المكونات" in df.columns else df.columns[0])

    # pre-load ingredients cache (if not loaded yet)
    try:
        load_ingredients_cache(conn)
    except Exception as e:
        logging.warning(f"Could not preload ingredients cache: {e}")

    today = datetime.now(TZ).date()

    if "تاريخ الطلب" in df.columns:
        df["تاريخ الطلب"] = pd.to_datetime(df["تاريخ الطلب"], errors="coerce").dt.date
        if PROCESS_ONLY_TODAY:
            df = df[df["تاريخ الطلب"] == today]

    if df.empty:
        logging.info(f"No orders to process in {file_name} after filters.")
        return 0

    processed_count = 0

    for _, row in df.iterrows():
        order = row.to_dict()

        # insert customer (use phone as unique key)
        insert_customer_if_not_exists(
            conn,
            order.get("الجوال"),
            order.get("اسم العميل"),
            order.get("المدينة"),
        )

        # insert order (now includes file_name)
        try:
            created_id = insert_order_and_get_created_id(conn, order, file_name)
        except Exception as e:
            logging.warning(f"Failed to insert order {order.get('رقم الطلب')} from {file_name}: {e}")
            continue

        # split components and insert orders_ingredients (with cleaning & heuristics)
        ingredients = []
        raw_components_value = order.get(ING_COL, order.get("المكونات", ""))  # try detected column, fallback to 'المكونات'
        for comp_raw in split_components(raw_components_value):
            raw_comp = comp_raw

            # cleaning steps
            comp = re.sub(r'\(.*?\)', '', comp_raw)  # remove parentheses content
            comp = comp.replace('\r', ' ').replace('\n', ' ').strip()
            comp = re.sub(r'[\"`«»“”]', '', comp).strip()
            comp = comp.split('-')[0].split('/')[0].strip()
            comp = re.sub(r'\s+', ' ', comp).strip()

            if not comp:
                continue

            # try to find ingredient id
            ing_id = find_ingredient_id(conn, comp)

            # fallback try short tokens if not found
            if ing_id is None:
                toks = comp.split()
                for take in (2, 1):
                    if len(toks) >= take:
                        cand = " ".join(toks[:take])
                        ing_id = find_ingredient_id(conn, cand)
                        if ing_id:
                            break

            # if found, insert relation
            if ing_id:
                ingredients.append(ing_id)
                insert_order_ingredient(conn, created_id, order.get("رقم الطلب"), ing_id)
            else:
                # log for later manual review (no CSV saved)
                logging.info(f"Order {order.get('رقم الطلب')}: ingredient not matched -> raw='{raw_comp}' cleaned='{comp}'")

        # normalize gender before fetching candidates
        normalized_gender = normalize_gender(order.get("الجنس"))

        # We MUST recommend something for every order. We do a strict pass first, then a relaxed fallback if strict produced nothing.

        candidates = get_perfume_candidates(conn, order.get("مناسبة العطر"), normalized_gender)
        scores_strict = []

        # Strict pass (apply MIN_MATCHES and richness filter)
        for sku in candidates:
            p_ing = get_perfume_ingredient_ids(conn, sku)
            if not p_ing:
                continue

            set_order = set(ingredients)
            set_perf = set(p_ing)
            match_count = len(set_order & set_perf)

            # minimal matches required
            if match_count < MIN_MATCHES:
                continue

            # enforce perfume richness compared to order
            required_perf_min = max(MIN_PERFUME_INGREDIENTS, int(len(ingredients) * MIN_PERFUME_TO_ORDER_RATIO))
            if len(p_ing) < required_perf_min:
                continue

            customer_coverage = match_count / max(1, len(set_order)) if set_order else 0.0
            perf_coverage = match_count / max(1, len(set_perf))
            union_len = len(set_order | set_perf)
            jaccard = match_count / max(1, union_len)

            final_score = customer_coverage * 100
            scores_strict.append((sku, final_score, match_count, jaccard, perf_coverage))

        selected_sku = None
        selected_score = 0.0

        if scores_strict:
            best = sorted(scores_strict, key=lambda x: (-x[1], -x[2], -x[3], -x[4], x[0]))[0]
            selected_sku, selected_score = best[0], best[1]
            try:
                insert_final(conn, created_id, selected_sku, selected_score)
            except Exception as e:
                logging.warning(f"Failed to insert final for Created ID {created_id}: {e}")
            logging.info(f"Best perfume (strict) for Created ID {created_id}: SKU={selected_sku}, Score={selected_score:.2f}")
        else:
            # Relaxed fallback: compute a fallback score for ALL candidates and pick best — ensures every order gets a recommendation
            fallback_scores = []
            for sku in candidates:
                p_ing = get_perfume_ingredient_ids(conn, sku)
                set_order = set(ingredients)
                set_perf = set(p_ing)
                match_count = len(set_order & set_perf)

                customer_coverage = match_count / max(1, len(set_order)) if set_order else 0.0
                perf_coverage = match_count / max(1, len(set_perf)) if set_perf else 0.0
                union_len = len(set_order | set_perf)
                jaccard = match_count / max(1, union_len) if union_len else 0.0

                # weighted fallback score (gives some weight to any partial overlap; not zero unless all zeros)
                fallback_score = (customer_coverage * 0.7 + jaccard * 0.2 + perf_coverage * 0.1) * 100

                # store also lengths to break ties preferring richer perfumes
                fallback_scores.append((sku, fallback_score, match_count, jaccard, perf_coverage, len(p_ing)))

            if fallback_scores:
                best = sorted(fallback_scores, key=lambda x: (-x[1], -x[2], -x[3], -x[4], -x[5], x[0]))[0]
                selected_sku, selected_score = best[0], best[1]
                try:
                    insert_final(conn, created_id, selected_sku, selected_score)
                except Exception as e:
                    logging.warning(f"Failed to insert final for Created ID {created_id}: {e}")
                logging.info(f"Best perfume (fallback) for Created ID {created_id}: SKU={selected_sku}, Score={selected_score:.2f}")
            else:
                # extreme fallback: no candidates found (shouldn't happen because get_perfume_candidates returns all perfumes as final fallback)
                logging.error(f"No perfume candidates available for order {order.get('رقم الطلب')}. Inserting SKU=0 with score=0.")
                try:
                    insert_final(conn, created_id, 0, 0.0)
                except Exception as e:
                    logging.warning(f"Failed to insert extreme fallback final for Created ID {created_id}: {e}")

        processed_count += 1

    logging.info(f"Finished processing file {file_name}: {processed_count} orders processed.")
    return processed_count

# ----------------- MAIN -----------------
def process_orders_folder(folder):
    # ensure archive folder exists
    os.makedirs(ARCHIVE_FOLDER, exist_ok=True)

    # build list of unprocessed files (checking DB)
    conn_check = get_db_conn()
    try:
        files_to_process = get_unprocessed_files(folder, conn_check)
    finally:
        conn_check.close()

    if not files_to_process:
        logging.info("No new order files to process.")
        return

    for full_path in files_to_process:
        file_name = os.path.basename(full_path)
        conn = get_db_conn()
        try:
            logging.info(f"Starting processing for: {file_name}")

            # process file and get count
            try:
                num_orders = process_order_file(conn, full_path)
            except Exception as e:
                logging.exception(f"Processing failed for {file_name}: {e}")
                num_orders = 0

            # mark processed (even if num_orders == 0, still mark to avoid retry)
            try:
                mark_file_processed(conn, file_name)
            except Exception as e:
                logging.warning(f"Failed to mark processed for {file_name}: {e}")

            # move to archive (if processed successfully) with retries and fallback
            try:
                dst = os.path.join(ARCHIVE_FOLDER, file_name)
                if os.path.exists(dst):
                    base, ext = os.path.splitext(file_name)
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    dst = os.path.join(ARCHIVE_FOLDER, f"{base}_{ts}{ext}")

                moved = False
                for attempt in range(3):
                    try:
                        shutil.move(full_path, dst)
                        moved = True
                        logging.info(f"Moved processed file to archive: {dst}")
                        break
                    except PermissionError as e:
                        logging.warning(f"Attempt {attempt+1}: PermissionError moving {file_name} -> {e}. Retrying in 1s...")
                        time.sleep(1)
                    except Exception as e:
                        logging.warning(f"Attempt {attempt+1}: Error moving {file_name} -> {e}. Retrying in 1s...")
                        time.sleep(1)

                if not moved:
                    try:
                        os.replace(full_path, dst)
                        moved = True
                        logging.info(f"Replaced (moved) processed file to archive using os.replace: {dst}")
                    except Exception as e:
                        logging.error(f"Final attempt failed to move {file_name}: {e}")
                        # leave the file in place — but we already marked it processed in the DB
            except Exception as e:
                logging.warning(f"Failed to move {file_name} to archive: {e}")

        finally:
            conn.close()

    logging.info("✅ Finished processing all new files in folder.")

if __name__ == "__main__":
    process_orders_folder(ORDERS_FOLDER)
