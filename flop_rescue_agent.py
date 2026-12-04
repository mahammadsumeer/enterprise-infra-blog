import re
import json
import statistics
import urllib.request
import urllib.parse
import streamlit as st
from agents_core import get_secret, call_llm, send_gmail, extract_youtube_transcript


def _yt_api(endpoint: str, params: dict) -> dict:
    yt_key = get_secret("YOUTUBE_API_KEY")
    if not yt_key:
        raise RuntimeError("YOUTUBE_API_KEY missing in Secrets.")
    params["key"] = yt_key
    s = chr(47)
    host = "www." + "googleapis" + ".com"
    url = f"https:{s}{s}{host}{s}youtube{s}v3{s}{endpoint}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CreatorOps/1.0"}), timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def _resolve_channel_feed(channel_input: str) -> tuple:
    """Resolves a UC... ID, @handle, or search query via YouTube Data API v3 into (channel_info, recent_videos)."""
    raw = (channel_input or "").strip()
    cid = ""
    if raw.startswith("UC") and len(raw) == 24:
        cid = raw
    else:
        handle = raw.split("@")[-1].split("/")[0].split("?")[0] if "@" in raw else ""
        if handle:
            res = _yt_api("channels", {"part": "snippet,contentDetails,statistics", "forHandle": handle})
            items = res.get("items", [])
            if items:
                cid = items[0]["id"]
        if not cid:
            res = _yt_api("search", {"part": "snippet", "type": "channel", "q": raw, "maxResults": 1})
            items = res.get("items", [])
            if items:
                cid = items[0]["snippet"]["channelId"]
    if not cid:
        return {}, []
    ch_res = _yt_api("channels", {"part": "snippet,contentDetails,statistics", "id": cid})
    ch_items = ch_res.get("items", [])
    if not ch_items:
        return {}, []
    ch = ch_items[0]
    ch_title = ch["snippet"]["title"]
    ch_desc = ch["snippet"].get("description", "")
    subs = int(ch["statistics"].get("subscriberCount", "0"))
    uploads_pid = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    try:
        pl = _yt_api("playlistItems", {"part": "contentDetails", "playlistId": uploads_pid, "maxResults": 10})
    except Exception:
        return {}, []
    vids_ids = [it["contentDetails"]["videoId"] for it in pl.get("items", [])]
    if not vids_ids:
        return {"title": ch_title, "subs": subs, "desc": ch_desc}, []
    vmeta = _yt_api("videos", {"part": "snippet,statistics", "id": ",".join(vids_ids)})
    s = chr(47)
    yt_base = "https:" + s + s + "://youtube.com" + s + "watch?v="
    videos = [
        {
            "video_id": v["id"],
            "title": v["snippet"]["title"],
            "views": int(v["statistics"].get("viewCount", "0")),
            "url": yt_base + v["id"],
        }
        for v in vmeta.get("items", [])
    ]
    return {"title": ch_title, "subs": subs, "desc": ch_desc}, videos


def _auto_discover_niche_channels(niche_query: str, limit: int = 8) -> list:
    """Discovers active channels via YouTube Data API v3 search."""
    res = _yt_api("search", {"part": "snippet", "type": "channel", "q": niche_query, "maxResults": limit})
    return [it["snippet"]["channelId"] for it in res.get("items", []) if it.get("snippet", {}).get("channelId")]


def render_flop_rescue_agent():
    st.header("🎯 Agent 9: Flop-Rescue & High-Signal Creator Outreach")
    st.caption("Uses YouTube Data API v3 to spot active creators whose latest video underperformed (<75% median views) and builds a Done-For-You Gift DM.")

    with st.expander("📩 Step 1: Interview Your Active Testers (1-Click Plain-Text Email)", expanded=True):
        checkin_to = st.text_input("Tester Emails (comma-separated)", value="atozknowledge.com@gmail.com, facollab@gmail.com")
        checkin_msg = st.text_area(
            "Founder Check-In Message",
            value="Hey! Saw you ran a video through CreatorOps recently — quick honest question from the founder:\nWhich part felt unhelpful, and what is the #1 repetitive task on your channel you wish AI handled automatically?",
            height=85
        )
        if st.button("📧 Send Founder Check-In Email Now"):
            recips = [e.strip() for e in checkin_to.split(",") if "@" in e]
            for em in recips:
                send_gmail(em, "Quick 10-sec question on your CreatorOps test?", checkin_msg)
            st.success(f"Sent plain-text founder check-in to {', '.join(recips)}!")

    niche_pick = st.selectbox(
        "Auto-Discover Niche (or paste custom @handles below)",
        ["Manual @handles below", "AI tools tutorial YouTube channel", "Cloud DevOps AWS tutorial", "Tech coding tutorial India", "Personal finance investing India"]
    )
    only_flops = st.checkbox("Only show underperforming ('flop') videos (< 75% of channel median views)", value=True)
    channels_raw = st.text_area("Target YouTube Channels (one @handle or UC... ID per line)", placeholder="@atozknowledge\n@NetworkChuck", height=90)

    if st.button("🔍 Scan Channels & Build Done-For-You Gift Packs", type="primary"):
        lines = [ln.strip() for ln in channels_raw.splitlines() if ln.strip()] or (_auto_discover_niche_channels(niche_pick) if niche_pick != "Manual @handles below" else [])
        if not lines:
            st.warning("Pick a niche or enter at least one YouTube @handle.")
            return
        for ch_in in lines[:8]:
            with st.spinner(f"Analyzing {ch_in}..."):
                try:
                    info, vids = _resolve_channel_feed(ch_in)
                    if not vids:
                        continue
                    latest = vids[0]
                    med_views = int(statistics.median([v["views"] for v in vids]))
                    ratio = round((latest["views"] / med_views) * 100) if med_views > 0 else 100
                    if only_flops and ratio >= 75:
                        continue
                    try:
                        transcript = extract_youtube_transcript(latest["url"]) or latest["title"]
                    except Exception:
                        transcript = latest["title"]
                    pack = call_llm([
                        {"role": "system", "content": "You are Agent 9: YouTube Packaging & High-Signal Creator Outreach Strategist. Output 3 sections: (1) 3 High-CTR Title + Thumbnail Text Rewrites, (2) Exact 30s Viral Clip Timestamp (start -> end) + Hook Caption, (3) Zero-Pitch Instagram/X DM (<55 words, no links, offers the gift upfront)."},
                        {"role": "user", "content": f"Channel: {info['title']} ({info['subs']:,} subs)\nLatest Video: {latest['title']} ({latest['views']:,} views vs {med_views:,} channel median)\nChannel Bio: {info['desc'][:500]}\nTranscript:\n{transcript[:6000]}"}
                    ])
                    with st.expander(f"🎁 {info['title']} ({info['subs']:,} subs) — '{latest['title']}' ({latest['views']:,} vs {med_views:,} median | {ratio}%)", expanded=True):
                        st.markdown(f"**Video Link:** {latest['url']}")
                        st.markdown(pack)
                except Exception as e:
                    st.error(f"{ch_in}: {e}")


def run_daily_flop_digest(max_packs: int = 5):
    """Generates up to 5 daily Flop-Rescue Gift Packs and emails the digest to the founder."""
    owner_email = get_secret("GMAIL_USER")
    if not owner_email:
        return
    niches = ["AI tools tutorial YouTube channel", "Cloud DevOps AWS tutorial", "Tech coding tutorial India", "Personal finance investing India"]
    packs = []
    for n in niches:
        for cid in _auto_discover_niche_channels(n, limit=5):
            if len(packs) >= max_packs:
                break
            info, vids = _resolve_channel_feed(cid)
            if not vids:
                continue
            latest = vids[0]
            med = int(statistics.median([v["views"] for v in vids]))
            ratio = round((latest["views"] / med) * 100) if med > 0 else 100
            if ratio >= 75:
                continue
            try:
                tr = extract_youtube_transcript(latest["url"]) or latest["title"]
            except Exception:
                tr = latest["title"]
            dm_pack = call_llm([
                {"role": "system", "content": "Output 3 sections: (1) 3 High-CTR Title + Thumbnail Text Rewrites, (2) Exact 30s Viral Clip Timestamp + Hook Caption, (3) Zero-Pitch Instagram/X DM (<55 words, no links)."},
                {"role": "user", "content": f"Channel: {info['title']} ({info['subs']:,} subs)\nVideo: {latest['title']} ({latest['views']:,} vs {med:,} median)\nTranscript:\n{tr[:5000]}"}
            ])
            packs.append(f"=== {info['title']} ({info['subs']:,} subs) | {ratio}% of median ===\nVideo: {latest['url']}\n{dm_pack}")
    if packs:
        send_gmail(owner_email, f"🎯 Daily Flop-Rescue Digest ({len(packs)} Ready-to-Send Creator DMs)", "\n\n".join(packs))


if __name__ == "__main__":
    run_daily_flop_digest(5)
