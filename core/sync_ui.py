"""The Streamlit side of sharing data with the phone: sign-in, status, and when to sync."""

from __future__ import annotations

import time

import streamlit as st

from core import sync

EVERY = 45          # seconds between checks for changes made on the phone
WAIT_IF_DOWN = 60   # after a failed try, leave the connection alone for a while


def _on() -> bool:
    return sync.configured() and sync.signed_in_as() is not None


def _run(force: bool = False) -> bool:
    """One sync. True if something here changed."""
    now, ss = time.time(), st.session_state
    if not force and now < ss.get("sync_wait_until", 0):
        return False
    try:
        changed = sync.sync()
        ss.sync_status, ss.sync_last, ss.sync_wait_until = "ok", now, 0
    except sync.SignedOut:
        ss.sync_status, ss.sync_wait_until, changed = "signin", now + WAIT_IF_DOWN, False
    except sync.CloudError:
        ss.sync_status, ss.sync_wait_until, changed = "offline", now + WAIT_IF_DOWN, False
    if changed:
        ss.data_version = ss.get("data_version", 0) + 1
    return changed


def fetch_from_phone() -> None:
    """Before a page is drawn: get the phone's changes, if we haven't looked for a while."""
    if _on() and time.time() - st.session_state.get("sync_last", 0) > EVERY:
        _run()


@st.fragment(run_every=EVERY)
def _keep_checking() -> None:
    """Keeps looking while the page just sits open."""
    if time.time() - st.session_state.get("sync_last", 0) >= EVERY - 5 and _run():
        st.rerun(scope="app")


def send_to_phone() -> None:
    """After a page is drawn: send anything that was just changed."""
    if not _on():
        return
    if sync.has_changes() and _run():
        st.rerun()
    text = {"ok": "Shared with your phone", "signin": "Sign in again on the Settings page to keep sharing",
            "offline": "Offline. Changes are saved here and sent later"}.get(st.session_state.get("sync_status"), "")
    if text:
        st.sidebar.caption(text)
    _keep_checking()


def account_box() -> None:
    """The sign-in part of the Settings page. Hidden on the public demo."""
    if not sync.configured():
        return
    email = sync.signed_in_as()
    with st.container(border=True):
        st.subheader("Share with your phone")
        if email and st.session_state.get("sync_status") != "signin":
            st.write(f"Signed in as {email}. Changes here show up on your phone, and the other way round.")
            a, b = st.columns(2)
            if a.button("Sync now", type="primary"):
                _run(force=True)
                st.rerun()
            if b.button("Sign out", help="Stops sharing. Everything stays saved on this laptop."):
                sync.sign_out()
                st.session_state.pop("sync_status", None)
                st.rerun()
            return
        st.write("Sign in to keep this laptop and your phone on the same data. "
                 "Everything already saved here is kept and copied to your private online account.")
        with st.form("sign-in"):
            mail = st.text_input("Email", value=email or "")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in", type="primary"):
                try:
                    sync.sign_in(mail.strip(), password)
                except sync.CloudError as e:
                    st.error(str(e))
                    return
                _run(force=True)
                st.rerun()
