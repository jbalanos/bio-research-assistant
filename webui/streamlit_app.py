import streamlit as st
import requests, os

API = os.getenv("API_URL", "http://localhost:8000")

st.title("Bio Research Assistant (I1)")
q = st.text_input("Enter a biomedical question:")
if st.button("Ask") and q:
    r = requests.post(f"{API}/ask", json={"question": q})
    st.write(r.json())
