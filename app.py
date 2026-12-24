import json, datetime, time
import streamlit as st
from astro_agent import client, tools, available_tools, SYSTEM_PROMPT  # Reuses your existing tools and Groq client!

def stream_text(text):  # Helper function that yields one word at a time for a live typing effect
    for word in text.split(" "):
        yield word + " "
        time.sleep(0.02)

st.set_page_config(page_title="AstroSathi AI", page_icon="🔮")


st.set_page_config(page_title="AstroSathi AI", page_icon="🔮")  # Sets the browser tab title and icon
st.title("🔮 AstroSathi — Vedic AI Astrologer")  # Displays the main heading at the top of the page
if "messages" not in st.session_state:  # Creates the chat memory list the first time the page loads
    st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
with st.sidebar:
    st.header("📜 Birth Details")
    name = st.text_input("Your Name", value="Kaustav")
    dob = st.date_input("Date of Birth", value=datetime.date(1998, 3, 7), min_value=datetime.date(1940, 1, 1))
    tob = st.time_input("Exact Birth Time", value=datetime.time(10, 30))
    city = st.text_input("Birth City", value="Guwahati")

    if st.button("✨ Start Consultation", use_container_width=True):
        intro = (
            f"Namaste! My name is {name}. I was born on {dob.strftime('%d %B %Y')} "
            f"at {tob.strftime('%H:%M')} in {city}. Please load my Kundli and greet me."
        )
        st.session_state.messages.append({"role": "user", "content": intro})


    if st.button("🔄 New Chat", use_container_width=True):  # <-- Add it right here!
        st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        st.rerun()

# 1. Display existing chat messages (skipping the hidden system prompt and raw tool JSON)
for msg in st.session_state.messages:
    role = msg["role"] if isinstance(msg, dict) else msg.role
    content = msg["content"] if isinstance(msg, dict) else msg.content
    if role in ["user", "assistant"] and content:
        with st.chat_message(role):
            st.markdown(content)

# 2. Listen for new user questions in the bottom chat bar
if prompt := st.chat_input("Ask about your marriage, job, or current Dasha..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

# 3. If the newest message in memory is from the user (either from the sidebar button OR chat input), run the Agent Loop!
last_msg = st.session_state.messages[-1]
if isinstance(last_msg, dict) and last_msg["role"] == "user":
    # 3. If the newest message in memory is from the user, run the Agent Loop!
    last_msg = st.session_state.messages[-1]
    if isinstance(last_msg, dict) and last_msg["role"] == "user":
        with st.chat_message("assistant"):
            with st.status("Consulting your Vedic birth chart...", expanded=False) as status:
                while True:
                    response = client.chat.completions.create(
                        model="openai/gpt-oss-120b",
                        messages=st.session_state.messages,
                        tools=tools,
                    )
                    msg = response.choices[0].message
                    st.session_state.messages.append(msg)

                    if not msg.tool_calls:
                        status.update(label="Reading complete!", state="complete")
                        reply_text = msg.content  # 1. Save reply here while inside status
                        break

                    for tool_call in msg.tool_calls:
                        fn_name = tool_call.function.name
                        args = json.loads(tool_call.function.arguments)
                        st.write(f"Running `{fn_name}`...")
                        result = available_tools[fn_name](**args)
                        st.session_state.messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": str(result),
                        })

            st.write_stream(stream_text(reply_text))  # 2. Stream here, aligned with 'with st.status(...)'!

