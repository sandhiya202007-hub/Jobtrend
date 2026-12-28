from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="JobTrend", page_icon="📈", layout="wide")

BASE = Path(__file__).parent
INDUSTRIES = ["IT", "Finance", "Healthcare", "Manufacturing", "Marketing"]
STAGES = ["Beginner", "Intermediate", "Advanced"]
LEVEL_ORDER = ["intern", "junior", "mid", "senior", "lead", "staff+", "manager+"]
NAME_MAP = {
    "IT": "IT",
    "Finance (Accounting/Finance)": "Finance",
    "Healthcare": "Healthcare",
    "Manufacturing (Industrial Products/Heavy Machinery)": "Manufacturing",
    "Marketing (Advertising/PR/MR/Events)": "Marketing",
}


def read(name):
    path = BASE / name
    if not path.exists():
        st.error(f"Missing data file: {name}. Upload it next to app.py.")
        st.stop()
    return pd.read_csv(path, low_memory=False)


@st.cache_data
def load_all():
    jobs = read("jobs_slim.csv")
    for c in ["fresher_friendly", "remote"]:
        jobs[c] = jobs[c].astype(str).str.lower().eq("true")

    act = read("jobspeak_nov2024_nov2026.csv")
    act = act[act["industry"].isin(NAME_MAP)].copy()
    act["industry"] = act["industry"].map(NAME_MAP)
    act["month"] = pd.to_datetime(act["month"])

    fc = read("forecasts.csv")
    fc["month"] = pd.to_datetime(fc["month"])

    acc = read("model_accuracy.csv")
    scope = read("career_scope.csv").set_index("industry")
    skills = read("skills_by_industry.csv")
    road = read("skills_roadmap.csv")

    sal = read("salary_table.csv")
    for c in ["salary_min_LPA", "salary_max_LPA"]:
        sal[c] = pd.to_numeric(sal[c], errors="coerce")
    return jobs, act, fc, acc, scope, skills, road, sal


jobs, act, fc, acc, scope, skills, road, sal = load_all()

st.sidebar.title("JobTrend")
st.sidebar.caption("Multi-industry employment analytics and job demand forecasting")
page = st.sidebar.radio(
    "Go to", ["Explore jobs", "Demand forecast", "Career guide", "Skill gap check", "About the data"]
)

# ---------------------------------------------------------------- Explore
if page == "Explore jobs":
    st.title("Explore jobs in India")
    pick = st.selectbox("Industry", ["All"] + INDUSTRIES)
    df = jobs if pick == "All" else jobs[jobs["industry"] == pick]

    c1, c2, c3 = st.columns(3)
    c1.metric("Job postings", f"{len(df):,}")
    c2.metric("Fresher-friendly", f"{df['fresher_friendly'].mean() * 100:.1f}%")
    c3.metric("Remote", f"{df['remote'].mean() * 100:.1f}%")

    if pick == "All":
        by_ind = df["industry"].value_counts().reindex(INDUSTRIES).reset_index()
        by_ind.columns = ["industry", "postings"]
        st.subheader("Postings by industry")
        st.plotly_chart(px.bar(by_ind, x="industry", y="postings"), width="stretch")

    lv = df["level"].value_counts().reindex(LEVEL_ORDER).dropna().reset_index()
    lv.columns = ["level", "postings"]
    st.subheader("Postings by job level")
    st.plotly_chart(px.bar(lv, x="level", y="postings"), width="stretch")

    loc = df["location"].value_counts().head(10).reset_index()
    loc.columns = ["location", "postings"]
    st.subheader("Top 10 locations")
    fig = px.bar(loc, x="postings", y="location", orientation="h")
    fig.update_layout(yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, width="stretch")

# --------------------------------------------------------------- Forecast
elif page == "Demand forecast":
    st.title("Demand forecast (next 6 months)")
    ind = st.selectbox("Industry", INDUSTRIES)
    a = act[act["industry"] == ind].sort_values("month")
    f = fc[fc["industry"] == ind].sort_values("month")

    fig = go.Figure()
    fig.add_scatter(x=a["month"], y=a["index_value"], mode="lines+markers", name="Actual")
    fig.add_scatter(x=f["month"], y=f["upper"], line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=f["month"], y=f["lower"], fill="tonexty", line=dict(width=0), name="Uncertainty range")
    fig.add_scatter(x=f["month"], y=f["forecast"], mode="lines+markers", line=dict(dash="dash"), name="Forecast")
    fig.update_layout(yaxis_title="Hiring index", xaxis_title="Month")
    st.plotly_chart(fig, width="stretch")

    if len(f):
        st.write(f"**Model used for this forecast:** {f['model'].iloc[0]}")
    st.subheader("Model accuracy (lower is better)")
    st.dataframe(acc[acc["industry"] == ind].set_index("model"), width="stretch")
    st.caption(
        "Values are the Naukri JobSpeak hiring-activity index, not job counts. "
        "Only 25 months of history were available, so read the forecast as a direction, not an exact number."
    )

# ------------------------------------------------------------ Career guide
elif page == "Career guide":
    st.title("Career guide")
    ind = st.selectbox("Industry", INDUSTRIES)
    s = scope.loc[ind]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Scope rating", s["scope_rating"])
    c2.metric("Demand trend", s["demand_trend"], f"{s['forecast_change_%']}%")
    c3.metric("Fresher-friendly jobs", f"{s['fresher_friendly_%']}%")
    c4.metric("Fresher / Mid salary (LPA)", f"{s['fresher_salary_LPA']} / {s['mid_salary_LPA']}")

    st.subheader("Skills roadmap")
    tabs = st.tabs(STAGES)
    for tab, stage in zip(tabs, STAGES):
        with tab:
            r = (road[(road["industry"] == ind) & (road["stage"] == stage)]
                 .sort_values("count", ascending=False).head(8))
            if r.empty:
                st.info("Not enough data for this stage.")
            else:
                fig = px.bar(r, x="count", y="skill", orientation="h")
                fig.update_layout(yaxis=dict(autorange="reversed"), xaxis_title="Job postings")
                st.plotly_chart(fig, width="stretch", key=f"road_{ind}_{stage}")
    if ind in ("Healthcare", "Manufacturing"):
        st.warning("Limited data for this industry, so treat its roadmap as a rough guide.")

    st.subheader("Approximate salary by role (LPA)")
    t = sal[sal["industry"] == ind][["role", "level", "salary_min_LPA", "salary_max_LPA"]]
    st.dataframe(t.dropna(subset=["salary_min_LPA"]), width="stretch", hide_index=True)
    st.caption(
        "Salary figures are approximate average ranges from AmbitionBox for the experience levels it shows. "
        "They are not taken from the job postings dataset."
    )
    st.caption(
        "Scope rating = points for demand trend, fresher-friendly share and fresher salary. "
        "It is a simple guide, not a prediction."
    )

# ---------------------------------------------------------- Skill gap check
elif page == "Skill gap check":
    st.title("Skill gap check")
    ind = st.selectbox("Target industry", INDUSTRIES)
    top_n = 10
    req = (skills[skills["industry"] == ind].sort_values("count", ascending=False).head(top_n).copy())
    options = (skills[skills["industry"] == ind].sort_values("count", ascending=False)
               .head(30)["skill"].tolist())
    mine = st.multiselect("Skills you already know", options)

    best_stage = (road[road["industry"] == ind].sort_values("count", ascending=False)
                  .drop_duplicates("skill").set_index("skill")["stage"])

    req["have"] = req["skill"].isin(mine)
    match = round(req["have"].mean() * 100)
    st.metric(f"Match with the top {top_n} skills", f"{match}%")
    st.progress(match / 100)

    missing = req[~req["have"]].copy()
    missing["stage"] = missing["skill"].map(best_stage).fillna("General")
    st.subheader("Skills to learn (most in demand first)")
    if missing.empty:
        st.success("You already know all of the top skills for this industry.")
    else:
        st.dataframe(
            missing[["skill", "count", "stage"]].rename(columns={"count": "job postings"}),
            width="stretch", hide_index=True,
        )
    st.caption(
        "Stage is the job level where a skill is asked for most often. "
        "It is a guide, because senior postings are more numerous in the data."
    )

# --------------------------------------------------------------- About
else:
    st.title("About the data")
    st.markdown(
        """
**Job postings:** Argus "Open Jobs in Every Field" (Kaggle), India rows only, cleaned and
de-duplicated, five industries.

**Demand history for forecasting:** Naukri JobSpeak hiring index (Info Edge), 25 months.
It is an index of hiring activity, not a count of jobs.

**Forecast models:** Prophet and ARIMA, compared with MAE and RMSE; the better one is used per industry.

**Salary:** approximate ranges from AmbitionBox, entered by hand with the source and date.

**Limitations**
- The job postings dataset began collecting in May 2026, so it cannot be used for long forecasts.
- Healthcare and Manufacturing have fewer postings with skills listed.
- Salary is available only for the roles in the salary table.
        """
    )
