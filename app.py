"""
Name:       Antonis Moraitis
CS230:      Section 2
Data:       Manhattan Coffee Shop Inspection Violations (NYC DOHMH)
URL:        https://cs230-final-project-v5vm65fq5ymoya4lzaumxc.streamlit.app/

Description:
My app is for a college student who is starting an internship in Midtown
and wants a clean coffee shop near the office. It uses NYC health
inspection data to show each shop's latest letter grade and its violations.
  Q1: Which coffee shops in <neighborhood> have a grade of <A/B/C>?   (map)
  Q2: Which <violation types> are most common in <neighborhoods>?     (bar chart)
  Q3: Which shops in <zip code> have had no critical violations
      since <date>?                                                   (table + bar chart)

LLM used: Claude (code generation and debugging)
References: Streamlit and PyDeck documentation; course lecture slides;
            the CS230 earthquake example app (st.bar_chart labels).
"""
# Run with: streamlit run app.py

#[DEPLOY]
# Link: https://cs230-final-project-v5vm65fq5ymoya4lzaumxc.streamlit.app/
#
# Files: the CSV is found next to app.py with a relative path, so the app works on
# the Streamlit server and on any laptop, from whatever folder it is started in.
# Dependencies: requirements.txt only has streamlit and pandas. PyDeck (for the
# map) comes installed with Streamlit, so I didn't have to add anything else.

from datetime import datetime
import os
import inspect
import pandas as pd
import pydeck as pdk
import streamlit as st

DATA_PATH = os.path.join(os.path.dirname(__file__), "manhattan_coffee_shop_violations.csv")   # the CSV sits next to app.py

# The data only has neighborhood codes like MN17, not names,
# so this dictionary turns them into real names for the dropdowns.
NEIGHBORHOODS = {
    "MN01": "Marble Hill-Inwood",
    "MN03": "Central Harlem North",
    "MN04": "Hamilton Heights",
    "MN06": "Manhattanville",
    "MN09": "Morningside Heights",
    "MN11": "Central Harlem South",
    "MN12": "Upper West Side",
    "MN13": "Chelsea-Flatiron-Union Square",
    "MN14": "Lincoln Square",
    "MN15": "Clinton (Hell's Kitchen)",
    "MN17": "Midtown-Midtown South",
    "MN19": "Turtle Bay-East Midtown",
    "MN20": "Murray Hill-Kips Bay",
    "MN21": "Gramercy",
    "MN22": "East Village",
    "MN23": "West Village",
    "MN24": "SoHo-TriBeCa-Little Italy",
    "MN25": "Battery Park City-Lower Manhattan",
    "MN27": "Chinatown",
    "MN28": "Lower East Side",
    "MN31": "Lenox Hill-Roosevelt Island",
    "MN32": "Yorkville",
    "MN33": "East Harlem South",
    "MN34": "East Harlem North",
    "MN35": "Washington Heights North",
    "MN36": "Washington Heights South",
    "MN40": "Upper East Side-Carnegie Hill",
    "MN50": "Stuyvesant Town-Cooper Village",
}

#[DICT_DRIVEN] AUGMENT – I added a hex color to the AI's grade dictionary, so this one
# dictionary now controls the grade labels in the Q1 multiselect, the map dot colors
# and the bar colors in the Q3 grade chart. That way I don't type colors in three places.
# Each grade has the label shown in the multiselect, the dot color for the map
# ([red, green, blue, opacity]) and the same color as hex for st.bar_chart.
GRADES = {
    "A": {"label": "A (best)", "color": [34, 139, 34, 200], "hex": "#228B22"},
    "B": {"label": "B", "color": [255, 165, 0, 200], "hex": "#FFA500"},
    "C": {"label": "C (worst)", "color": [220, 20, 60, 200], "hex": "#DC143C"},
}

# The options for the Q2 radio button. Each one says which critical_flag to keep,
# what color the bars should be, and a short note that shows under the chart.
SEVERITY = {
    "All violations": {
        "flag": None,
        "color": "#4C78A8",
        "note": "Shows every violation, critical or not.",
    },
    "Critical only": {
        "flag": "Critical",
        "color": "#DC143C",
        "note": "Critical violations are the ones most likely to make someone sick, "
                "like food held at the wrong temperature or signs of mice.",
    },
    "Not critical only": {
        "flag": "Not Critical",
        "color": "#FFA500",
        "note": "Non-critical violations are usually about upkeep, like dirty "
                "surfaces or missing signs. They matter less for your health.",
    },
}

FIRST_DATE = "2025-01-01"   # the date the Q3 box starts with


#[STR_CLEAN] IDENTIFY & EXPLAIN
# The AI wrote clean_text and I kept it after testing it on the street column.
# The dba (shop name) and street columns are all caps, and some have extra
# spaces in the middle, like 'WEST   32 STREET'. split() with nothing inside
# splits on any number of spaces, so the empty pieces just disappear.
# Then " ".join puts the words back with one space, and title() fixes the caps.
# Example: 'WEST   32 STREET' -> ['WEST', '32', 'STREET'] -> 'WEST 32 STREET'
#          -> 'West 32 Street'.  A blank cell (NaN) becomes "".
def clean_text(text):
    """Gets rid of the extra spaces inside a string and makes it title case.
    Example: 'WEST   32 STREET' -> 'West 32 Street'"""
    if not isinstance(text, str):     # blank cells come in as NaN, not text
        return ""
    words = text.split()              # split() with nothing inside drops the extra spaces
    return " ".join(words).title()


def short_label(text, max_chars=45):
    """The violation descriptions are really long (up to 350 characters) and
    don't fit on a chart. This keeps the first sentence and adds whole words
    until it hits max_chars, then puts '...' at the end."""
    if not isinstance(text, str):
        return "Unknown"
    first_sentence = text.split(".")[0].strip()
    if len(first_sentence) <= max_chars:
        return first_sentence
    label = ""
    for word in first_sentence.split():
        if len(label) + len(word) + 1 > max_chars:
            break
        label = (label + " " + word).strip()
    return label.rstrip(",;:") + "..."


@st.cache_data
def load_data(path=DATA_PATH):
    """Reads the CSV and cleans up the columns I use in the app.
    There is still one row per violation, just like in the original file."""
    df = pd.read_csv(path)

    # clean up the shop names and streets, then put together a full address
    df["dba"] = df["dba"].apply(clean_text)
    df["street"] = df["street"].apply(clean_text)
    df["building"] = df["building"].fillna("").astype(str)
    df["address"] = (df["building"] + " " + df["street"]).str.strip()

    # zip codes are stored as decimals (10001.0), so I turn them into '10001'
    df["zipcode"] = df["zipcode"].apply(lambda z: str(int(z)) if pd.notna(z) else "")

    # dates come in as text like '2026-10-26T00:00:00.000', so I turn them into real dates
    df["inspection_date"] = pd.to_datetime(df["inspection_date"], errors="coerce")
    df["grade_date"] = pd.to_datetime(df["grade_date"], errors="coerce")

    # add a column with the neighborhood name, using my dictionary
    df["neighborhood"] = df["nta"].map(NEIGHBORHOODS)
    return df


def current_grades(df, need_location=True):
    """Returns one row per shop with its most recent A, B or C grade.
    Rows with no letter grade are skipped (blank, N = not graded yet, Z = pending).
    If need_location is True (for the map), shops without a location I can
    put on the map are dropped too."""
    graded = df[df["grade"].isin(list(GRADES.keys()))]
    graded = graded.sort_values("grade_date")
    latest = graded.groupby("camis").tail(1)            # after sorting, the last row is the newest grade

    # a few shops have no coordinates or 0,0, which would put a dot in the ocean
    if need_location:
        latest = latest[latest["latitude"].notna() & (latest["latitude"] != 0)]
    return latest


#[REUSE_FUNC] AUGMENT – the AI's first version only filtered Q1, by one neighborhood
# and the grades. I added zipcode, critical and since, and made neighborhoods a list,
# so now this one function does the filtering for all three questions:
# Q1 (neighborhood + grades), Q2 (neighborhoods + critical flag), Q3 (zip code + date).
# Every filter starts as None, which means "don't filter on this".
def filter_data(data, neighborhoods=None, grades=None, zipcode=None,
                critical=None, since=None):
    """Filters the rows by any mix of neighborhoods (list), grades (list),
    zip code, critical flag and a start date. A filter left as None is skipped."""
    result = data
    if neighborhoods is not None:
        result = result[result["neighborhood"].isin(neighborhoods)]
    if grades is not None:
        result = result[result["grade"].isin(grades)]
    if zipcode is not None:
        result = result[result["zipcode"] == zipcode]
    if critical is not None:
        result = result[result["critical_flag"] == critical]
    if since is not None:
        result = result[result["inspection_date"] >= since]
    return result


def shop_map(shops):
    """Builds the PyDeck map: one dot per shop, colored by its grade, with
    a tooltip that shows the name, address and grade when you hover."""
    shops = shops.copy()   # work on a copy so the original table doesn't change
    shops["color"] = shops["grade"].apply(lambda g: GRADES[g]["color"])
    shops["grade_date_text"] = shops["grade_date"].dt.strftime("%b %d, %Y")

    layer = pdk.Layer(
        "ScatterplotLayer",
        data=shops[["dba", "address", "grade", "grade_date_text",
                    "latitude", "longitude", "color"]],
        get_position="[longitude, latitude]",
        get_fill_color="color",
        get_radius=40,          # dot size in meters
        pickable=True,          # needed for the tooltip to show on hover
    )
    # center the map on the shops that are being shown
    view = pdk.ViewState(
        latitude=shops["latitude"].mean(),
        longitude=shops["longitude"].mean(),
        zoom=14,
    )
    tooltip = {"html": "<b>{dba}</b><br/>{address}<br/>"
                       "Grade: <b>{grade}</b> (graded {grade_date_text})"}
    return pdk.Deck(layers=[layer], initial_view_state=view, tooltip=tooltip,
                    map_style=None)


#[AI_REWRITE] REVISE / REWRITE
# This is the version the AI gave me. It does everything in one long chain.
# It works, but it's hard to read and I can't check it one step at a time.
#
# def top_violations(rows, n=10):
#     return (rows.dropna(subset=["violation_description"])
#                 .groupby(["violation_code", "violation_description"])
#                 .size().nlargest(n).rename("Citations").reset_index()
#                 .assign(Violation=lambda d: d["violation_code"] + ": "
#                         + d["violation_description"].map(short_label))
#                 [["Violation", "Citations", "violation_description"]])

def top_violations(rows, n=10):
    """Counts how often each violation shows up in rows and returns the
    n most common ones as a table, with a short label for the chart."""
    # step 1: skip the rows that have no violation written down
    rows = rows[rows["violation_description"].notna()]

    # step 2: count each description (value_counts already sorts biggest first)
    counts = rows["violation_description"].value_counts()

    # step 3: keep only the top n
    counts = counts.head(n)

    # step 4: build the table one row at a time, with the code in front of a short
    # label, so two different violations never end up with the same name
    table_rows = []
    for description, total in counts.items():
        code = rows[rows["violation_description"] == description]["violation_code"].iloc[0]
        table_rows.append({
            "Violation": f"{code}: {short_label(description)}",
            "Citations": total,
            "Full description": description,
        })
    return pd.DataFrame(table_rows)


def page_q1(df, shops):
    """Page for Q1: the user picks a neighborhood and grades and sees them on the map."""
    st.header("Where can I get a clean coffee?")
    st.write("Pick a neighborhood and the grades you're willing to accept. "
             "Each dot is a coffee shop, colored by its most recent letter "
             "grade from the NYC Health Department.")

    # dropdown of neighborhood names, starting on Midtown because that's where my user works
    names = sorted(shops["neighborhood"].dropna().unique())
    default_index = names.index("Midtown-Midtown South") if "Midtown-Midtown South" in names else 0
    neighborhood = st.selectbox("Neighborhood", names, index=default_index)

    # all three grades are picked to start with
    grade_choices = st.multiselect(
        "Grades to show", list(GRADES.keys()), default=list(GRADES.keys()),
        format_func=lambda g: GRADES[g]["label"],
    )

    # if the user takes off every grade there's nothing to show, so I tell them
    if not grade_choices:
        st.warning("Choose at least one grade to see shops.")
        return

    # if no shop matches, show a message instead of an empty map
    result = filter_data(shops, neighborhoods=[neighborhood], grades=grade_choices)
    if result.empty:
        st.info(f"No coffee shops in {neighborhood} have a grade of "
                f"{', '.join(grade_choices)}. Try adding more grades.")
        return

    st.write(f"**{len(result)}** coffee shop(s) in {neighborhood} match.")
    st.pydeck_chart(shop_map(result))
    st.caption("Green = A, orange = B, red = C. Grades can be months old, and "
               "shops still waiting for a grade (N or Z) are not shown.")


def page_q2(df, shops):
    """Page for Q2: the user picks neighborhoods and a severity and sees the
    10 most common violations there in a bar chart."""
    st.header("What goes wrong most often?")
    st.write("A grade is just one letter. This page shows which problems inspectors "
             "actually find most in the neighborhoods you pick, so you know what "
             "a low grade usually means.")

    names = sorted(df["neighborhood"].dropna().unique())
    default = ["Midtown-Midtown South"] if "Midtown-Midtown South" in names else names[:1]
    chosen = st.multiselect("Neighborhoods", names, default=default)
    severity = st.radio("Which violations?", list(SEVERITY.keys()), horizontal=True)

    if not chosen:
        st.warning("Choose at least one neighborhood to see its violations.")
        return

    rows = filter_data(df, neighborhoods=chosen, critical=SEVERITY[severity]["flag"])
    top = top_violations(rows)
    if top.empty:
        st.info(f"No {severity.lower()} were found in {', '.join(chosen)}. "
                "Try another neighborhood or choose 'All violations'.")
        return

    shop_count = rows["camis"].nunique()
    st.write(f"**{len(rows)}** citations at **{shop_count}** coffee shop(s) "
             f"in {', '.join(chosen)}. These are the {len(top)} most common:")

    #[LIST_COMP] IDENTIFY & EXPLAIN
    # The AI wrote this list comprehension to make the bar labels. st.bar_chart cuts
    # long names off, so each bar gets a short label: its rank plus the violation code.
    # enumerate() gives the position i (it starts at 0, so I add 1) and the label,
    # and split(':')[0] keeps only the part before the colon, which is the code.
    # Example (Midtown, all violations):
    # ["10F: Non-food contact surface...", "06D: Food contact surface..."]
    #   becomes ["#1 10F", "#2 06D"]
    # The rank keeps the labels unique even when two bars have the same code (02B, 04N,
    # 06C and 10F each have two descriptions). The table under the chart explains each one.
    top["Rank"] = [f"#{i + 1} {label.split(':')[0]}" for i, label in enumerate(top["Violation"])]
    st.subheader(f"Top {len(top)} {severity.lower()} in {', '.join(chosen)}")
    st.bar_chart(
        top,
        x="Rank",
        y="Citations",
        color=SEVERITY[severity]["color"],
        horizontal=True,
        **({"sort": "-Citations"} if "sort" in inspect.signature(st.bar_chart).parameters else {}),  # biggest bar on top; older Streamlit versions have no sort option
        x_label="Violation (see table below)", y_label="Number of citations (2019-2026)",
    )
    st.caption(SEVERITY[severity]["note"] + " Counts are citations, not shops: one shop "
               "can be cited for the same thing at several inspections.")

    with st.expander("What each bar means", expanded=True):
        st.dataframe(top[["Rank", "Violation", "Citations", "Full description"]],
                     hide_index=True)


#[INPUT_CHECK] AUGMENT – the Q3 date is typed by hand, so it can be wrong.
# I added a try/except for text that isn't a real date (like '2025-13-40' or 'june'),
# and if statements for an empty box, a date after the last inspection and a date
# before the data starts. Each case shows a message instead of crashing the app.
def read_date(date_text, first_date, last_date):
    """Turns what the user typed into a date. If the text is empty, isn't a
    date or is out of range, it shows a helpful message and returns None."""
    date_text = date_text.strip()
    if date_text == "":
        st.warning("Type a date to start, for example 2025-01-01.")
        return None
    try:
        since = datetime.strptime(date_text, "%Y-%m-%d")
    except ValueError:
        st.error(f"'{date_text}' isn't a date I can read. "
                 "Use year-month-day with dashes, like 2025-01-01.")
        return None

    if since > last_date:
        st.warning(f"That date is after the last inspection in the data "
                   f"({last_date:%Y-%m-%d}), so there is nothing to check. "
                   "Pick an earlier date.")
        return None
    if since < first_date:
        st.info(f"The data starts on {first_date:%Y-%m-%d}, so I'm using "
                "every inspection in the file.")
    return since


def clean_shops_since(df, zipcode, since):
    """Finds the shops in zipcode that were inspected on or after since and
    had no critical violations at any of those inspections."""
    recent = filter_data(df, zipcode=zipcode, since=since)
    if recent.empty:
        return recent

    # shops that got at least one critical violation during that time
    critical_ids = recent[recent["critical_flag"] == "Critical"]["camis"].unique()
    clean = recent[~recent["camis"].isin(critical_ids)].copy()

    # one row per shop: its last inspection date and how many minor violations it had
    clean["minor"] = clean["critical_flag"] == "Not Critical"
    table = clean.groupby("camis").agg(
        Shop=("dba", "first"),
        Address=("address", "first"),
        Last_inspection=("inspection_date", "max"),
        Minor_violations=("minor", "sum"),
    ).reset_index()
    return table


def page_q3(df, shops):
    """Page for Q3: the user picks a zip code and types a date, and sees the shops
    with no critical violations since then, plus the grades in that zip code."""
    st.header("Which shops have stayed clean?")
    st.write("A shop can have an A today and still have had a serious problem "
             "a few months ago. Pick your zip code and a start date to see the "
             "shops that had no critical violations at any inspection since then.")

    # zip code dropdown with the neighborhood next to each zip, so it's easier to pick
    zip_names = df[df["zipcode"] != ""].groupby("zipcode")["neighborhood"].first()
    zips = sorted(zip_names.index)
    labels = [f"{z} ({zip_names[z]})" for z in zips]
    default_index = zips.index("10036") if "10036" in zips else 0
    zip_choice = st.selectbox("Zip code", labels, index=default_index)
    zipcode = zip_choice.split()[0]        # '10036 (Midtown-Midtown South)' -> '10036'

    first_date = df["inspection_date"].min()
    last_date = df["inspection_date"].max()
    date_text = st.text_input("No critical violations since (YYYY-MM-DD)", FIRST_DATE)
    since = read_date(date_text, first_date, last_date)
    if since is None:
        return

    inspected = filter_data(df, zipcode=zipcode, since=since)["camis"].nunique()
    table = clean_shops_since(df, zipcode, since)
    if inspected == 0:
        st.info(f"No coffee shops in {zipcode} were inspected since "
                f"{since:%Y-%m-%d}. Try an earlier date.")
        return
    if table.empty:
        st.info(f"All {inspected} coffee shop(s) inspected in {zipcode} since "
                f"{since:%Y-%m-%d} had at least one critical violation.")
        return

    # add each shop's current grade from Q1 (some don't have one yet)
    grades = current_grades(df, need_location=False).set_index("camis")["grade"]
    table["Grade"] = table["camis"].map(grades).fillna("Not graded")
    table = table.sort_values(["Grade", "Shop"])
    table["Last_inspection"] = table["Last_inspection"].dt.strftime("%Y-%m-%d")

    st.write(f"**{len(table)}** of the **{inspected}** coffee shop(s) inspected in "
             f"{zipcode} since {since:%Y-%m-%d} had no critical violations.")
    st.dataframe(
        table[["Shop", "Address", "Grade", "Last_inspection", "Minor_violations"]],
        hide_index=True,
        column_config={"Last_inspection": "Last inspection",
                       "Minor_violations": "Minor violations"},
    )
    st.caption("Only shops inspected since your date are counted, because a shop "
               "with no inspection has no record either way.")

    # bar chart of the current grades of every graded shop in this zip code,
    # one column per grade so each bar gets its own color from GRADES
    zip_shops = filter_data(current_grades(df, need_location=False), zipcode=zipcode)
    st.subheader(f"Current grades of all coffee shops in {zipcode}")
    if zip_shops.empty:
        st.info("None of the shops in this zip code has a letter grade yet.")
        return
    counts = zip_shops["grade"].value_counts()
    chart = pd.DataFrame({"Grade": list(GRADES.keys())})
    for g in GRADES:
        chart[GRADES[g]["label"]] = [counts.get(g, 0) if g == other else 0 for other in GRADES]
    st.bar_chart(chart, x="Grade", y=[GRADES[g]["label"] for g in GRADES],
                 color=[GRADES[g]["hex"] for g in GRADES],
                 x_label="Letter grade", y_label="Number of coffee shops")
    st.caption("This chart counts every graded shop in the zip code, not only the "
               "ones in the table, so you can compare.")


# sidebar choices: the label in the radio button and the function that draws the page
PAGES = {
    "Q1: Shops by grade (map)": page_q1,
    "Q2: Common violations (chart)": page_q2,
    "Q3: No critical violations (table)": page_q3,
}


def main():
    st.set_page_config(page_title="Clean Coffee Finder", page_icon="☕")
    st.title("☕ Clean Coffee Finder: Manhattan")

    df = load_data()
    shops = current_grades(df)

    # sidebar for switching between the three questions
    page = st.sidebar.radio("Question", list(PAGES.keys()))
    st.sidebar.caption("Data: NYC Health Department inspections of Manhattan "
                       "coffee shops, 2019 to October 2026.")
    PAGES[page](df, shops)


main()
