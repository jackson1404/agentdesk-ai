"""Minimal UI for the tested first milestone. No remote calls in mock mode."""
import streamlit as st
from dotenv import load_dotenv

from agentdesk.llm.router import ModelRouter
from agentdesk.services.support import answer_shipment
from agentdesk.tools.synthetic import SyntheticOrderTools

load_dotenv()
st.set_page_config(page_title="AgentDesk AI", page_icon="📦", layout="centered")
st.title("📦 AgentDesk AI")
st.caption("Synthetic order investigation · Grounded LLM drafts · Execution trace")


@st.cache_resource
def get_tools() -> SyntheticOrderTools:
    return SyntheticOrderTools()


tools = get_tools()
router = ModelRouter()
st.info(f"Inference mode: {router.mode}. Default mock mode uses no API keys or paid calls.")
order_id = st.selectbox("Select a synthetic order", sorted(tools.orders.keys()))
question = st.text_area("Customer question", value="Why hasn't my order arrived yet?")

if st.button("Investigate shipment", type="primary"):
    result = answer_shipment(question, order_id, tools, router)
    st.subheader("Support response")
    st.write(result.answer)
    st.caption(f"Status: {result.status} · Model route: {result.model_route or 'none'}")
    if result.model_route == "mock":
        st.caption("Demonstration response generated deterministically; no model inference was used.")
    if result.is_ai_draft:
        st.warning("AI-generated draft; evaluate groundedness before real customer use.")
    with st.expander("Execution trace and verified evidence", expanded=True):
        st.write(" → ".join(result.evidence.tool_trace) or "No tools executed")
        st.json(result.evidence.model_dump())
st.divider()
st.caption("Educational portfolio demo. Synthetic records only; no real order changes or refunds.")
