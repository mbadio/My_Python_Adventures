import streamlit as st
import random

# Set up the application
st.set_page_config(page_title="Panther Labs")

# Display the title
st.title("🐾 Panther Labs")
st.subheader("How are you feeling today?")

# Collect user input
name = st.text_input("Enter your first name")

# Create a dropdown menu
mood = st.selectbox(
    "Choose your mood",
    ["Happy", "Tired", "Stressed", "Bored"]
)

# Create a dictionary of recommendations
messages = {
    "Happy": "Share your happiness with someone!",
    "Tired": "Take a little break and recharge.",
    "Stressed": "Take a deep breath. You've got this!",
    "Bored": "Try creating something new today."
}

# Create a button
if st.button("Get My Recommendation"):

    if name:
        st.success(f"Hello, {name}!")
        st.write(messages[mood])
        st.balloons()

    else:
        st.warning("Please enter your name.")
