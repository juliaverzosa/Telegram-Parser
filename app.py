import streamlit as st
import re
from googleapiclient.discovery import build
from google.oauth2.service_account import Credentials
import pandas as pd
from datetime import datetime
import os
import json

# Configuration
SPREADSHEET_ID = '163qEg3eJ6cHY8RjnMeiargVhDjdzZxVJD8dy4uBYtd8'
RANGE_NAME = 'Sheet1!A2:F'
SCOPES = ['https://www.googleapis.com/auth/spreadsheets']

# Initialize Google Sheets API
@st.cache_resource
def init_google_sheets():
    try:
        # Check if Streamlit Secrets are available (production)
        if 'gcp_service_account' in st.secrets:
            # Use Streamlit Secrets
            creds_info = dict(st.secrets['gcp_service_account'])
            creds = Credentials.from_service_account_info(creds_info, scopes=SCOPES)
            st.success("✅ Using Google Cloud credentials from Streamlit Secrets")
        else:
            # For local development, check if credentials.json exists
            SERVICE_ACCOUNT_FILE = 'credentials.json'
            if os.path.exists(SERVICE_ACCOUNT_FILE):
                creds = Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
                st.warning("⚠️ Using local credentials file")
            else:
                # No credentials available
                st.warning("⚠️ Google Sheets not configured")
                st.info("""
                To enable Google Sheets functionality:
                1. For production: Add credentials to Streamlit Secrets
                2. For local testing: Place credentials.json in app directory
                """)
                return None
                
        service = build('sheets', 'v4', credentials=creds)
        return service.spreadsheets()
    except Exception as e:
        st.error(f"Error initializing Google Sheets API: {e}")
        return None

# Extract data from the specific format
def extract_teams(message):
    lines = message.strip().split('\n')
    extracted_rows = []
    date = ""
    
    # Try to find date in the message
    for line in lines:
        line = line.strip()
        if line.upper().startswith("DATE:"):
            date_match = re.search(r'Date[:\-]?\s*(.+)', line, re.IGNORECASE)
            if date_match:
                date = date_match.group(1).strip()
                # Remove "EOD" if present
                date = re.sub(r'\s*EOD$', '', date, flags=re.IGNORECASE)
                break
    
    # If no date found, use today's date
    if not date:
        date = datetime.now().strftime("%B %d, %Y").upper()
    
    # Extract team data
    for line in lines:
        line = line.strip()
        # Skip empty lines, date lines, and summary lines
        if (not line or 
            line.upper().startswith("DATE:") or 
            line.upper().startswith("DISPATCHED=") or
            line.upper().startswith("COMPLETED=") or
            line.upper().startswith("DELAYED=") or
            re.match(r'^\d+\s+[A-Z]+', line) or  # Lines like "3 CCIW"
            line.isdigit() or  # Lines with just numbers
            "TEAM" in line.upper()):  # Skip team summary lines
            continue
        
        # Look for patterns like "GOC-ONG DOMINGUEZ 6/0/6"
        pattern = r'^([A-Za-z\-]+(?:\s+[A-Za-z\-]+)*)\s+(\d+)\/(\d+)\/(\d+)$'
        match = re.search(pattern, line)
        if match:
            names = match.group(1).strip()
            dispatch = match.group(2)
            delay = match.group(3)
            completion = match.group(4)
            
            # Split names into senior and junior
            if '/' in names:
                name_parts = names.split('/')
                senior = name_parts[0].strip()
                junior = name_parts[1].strip() if len(name_parts) > 1 else ""
            else:
                name_parts = names.rsplit(' ', 1)
                if len(name_parts) == 2:
                    senior = name_parts[0].strip()
                    junior = name_parts[1].strip()
                else:
                    senior = names
                    junior = ""
            
            extracted_rows.append([senior, junior, dispatch, delay, completion, date])
    
    return extracted_rows

# Main app
def main():
    st.set_page_config(
        page_title="Globe Telegram Parser", 
        layout="wide",
        page_icon="📊"
    )
    
    # Custom CSS
    st.markdown("""
        <style>
        .main { background-color: #EAEEF3; }
        .report-box {
            background-color: white; color: black; padding: 2rem; border-radius: 15px;
            max-width: 700px; margin: auto; box-shadow: 0 4px 12px rgba(0,0,0,0.2);
        }
        textarea { font-family: monospace; font-size: 15px; }
        .stButton button { background-color: #002856; color: white; }
        </style>
    """, unsafe_allow_html=True)
    
    # Header
    col1, col2 = st.columns([1, 6])
    with col1:
        try: 
            st.image("globelogo.png", width=100)
        except: 
            st.warning("Logo image not found")
    with col2:
        st.markdown("## Globe Telegram Report Parser")
        st.markdown("Submit team reports directly to Google Sheets")
    
    # Initialize Google Sheets
    sheet = init_google_sheets()
    
    # Initialize session state
    if 'message_text' not in st.session_state:
        st.session_state.message_text = ""
    if 'submitted' not in st.session_state:
        st.session_state.submitted = False
    if 'extracted_data' not in st.session_state:
        st.session_state.extracted_data = None
    
    # Input area
    st.markdown("### Paste Report Message")
    
    with st.form("telegram_form"):
        message = st.text_area(
            "Paste the report message below", 
            height=300,
            value=st.session_state.message_text,
            placeholder="""DAVAO NORTH INSTALL
Date: JULY 30, 2025

GOC-ONG DOMINGUEZ 6/0/6
HADLOCON ADSILICA 5/4/1
BERNADOS PERCALES 6/3/3
ALPAS COLOMA 7/6/1
AMAD TELEBRICO 6/1/5
PALERMO GALOT 7/4/3
"""
        )
        
        submitted = st.form_submit_button("Parse Data", type="primary")
    
    if submitted:
        if message.strip() == "":
            st.warning("Please paste a message first.")
        else:
            try:
                with st.spinner("Extracting data..."):
                    extracted_rows = extract_teams(message)
                    st.session_state.extracted_data = extracted_rows
                
                if extracted_rows:
                    st.success(f"Found {len(extracted_rows)} team entries!")
                    df = pd.DataFrame(extracted_rows, 
                                     columns=["Senior", "Junior", "Dispatch", "Delay", "Completion", "Date"])
                    st.dataframe(df)
                    st.session_state.message_text = message
                else:
                    st.warning("No valid team data found. Please check the format.")
                    st.info("""
                    Expected format:
                    - Each line should contain names followed by numbers like: 6/0/6
                    - Example: "GOC-ONG DOMINGUEZ 6/0/6"
                    - Example: "HADLOCON ADSILICA 5/4/1"
                    """)
                    
            except Exception as e:
                st.error(f"Error: {str(e)}")
    
    # Show confirmation and submission section
    if st.session_state.extracted_data:
        if sheet:
            confirm = st.checkbox("Confirm submission to Google Sheets")
            if confirm:
                if st.button("Final Submit to Google Sheets"):
                    with st.spinner("Submitting to Google Sheets..."):
                        try:
                            result = sheet.values().append(
                                spreadsheetId=SPREADSHEET_ID,
                                range=RANGE_NAME,
                                valueInputOption="USER_ENTERED",
                                body={"values": st.session_state.extracted_data}
                            ).execute()
                            
                            st.success(f"✅ Successfully submitted {len(st.session_state.extracted_data)} rows to Google Sheets!")
                            st.balloons()
                            
                            # Clear the input and data
                            st.session_state.message_text = ""
                            st.session_state.extracted_data = None
                            st.session_state.submitted = True
                            
                        except Exception as e:
                            st.error(f"Error submitting to Google Sheets: {str(e)}")
                            st.info("Please ensure: 1) Your service account has edit access to the Google Sheet, 2) The Sheet ID is correct, 3) The Google Sheet exists")
        else:
            st.warning("Google Sheets not configured. Data extraction completed but cannot submit to Sheets.")
            
            # Show extracted data
            df = pd.DataFrame(st.session_state.extracted_data, 
                             columns=["Senior", "Junior", "Dispatch", "Delay", "Completion", "Date"])
            st.dataframe(df)
            
            if st.button("Clear Data"):
                st.session_state.extracted_data = None
                st.session_state.message_text = ""
    
    # Clear form using JavaScript if submitted
    if st.session_state.submitted:
        st.markdown(
            """
            <script>
            const textArea = document.querySelector("textarea");
            if (textArea) { textArea.value = ""; }
            </script>
            """,
            unsafe_allow_html=True
        )
        st.session_state.submitted = False

    # Instructions section
    with st.expander("ℹ️ How to use this app & Setup Instructions"):
        st.markdown("""
        ## Setup Instructions:
        
        **For Production (Streamlit Cloud):**
        1. Go to your app settings → Secrets
        2. Add your Google Cloud credentials in TOML format:
        ```toml
        [gcp_service_account]
        type = "service_account"
        project_id = "your-project-id"
        private_key_id = "your-private-key-id"
        private_key = "-----BEGIN PRIVATE KEY-----\\nYOUR_KEY\\n-----END PRIVATE KEY-----\\n"
        client_email = "your-service-account@project.iam.gserviceaccount.com"
        client_id = "your-client-id"
        auth_uri = "https://accounts.google.com/o/oauth2/auth"
        token_uri = "https://oauth2.googleapis.com/token"
        auth_provider_x509_cert_url = "https://www.googleapis.com/oauth2/v1/certs"
        client_x509_cert_url = "https://www.googleapis.com/robot/v1/metadata/x509/your-service-account%40project.iam.gserviceaccount.com"
        ```
        3. Ensure your service account has access to the Google Sheet
        
        **For Local Development:**
        1. **Create a Service Account** in Google Cloud Console
        2. **Download the credentials.json** file
        3. **Place credentials.json** in the same folder as this app
        4. **Share your Google Sheet** with the service account email
        
        ## How to use:
        1. Copy the entire report message from Telegram
        2. Paste it into the text area above
        3. Click 'Parse Data'
        4. Review the extracted data
        5. Confirm submission to send the data to Google Sheets (if configured)
        
        **Expected format:**
        ```
        DAVAO NORTH INSTALL
        Date: JULY 30, 2025
        
        GOC-ONG DOMINGUEZ 6/0/6
        HADLOCON ADSILICA 5/4/1
        BERNADOS PERCALES 6/3/3
        ALPAS COLOMA 7/6/1
        ```
        """)

if __name__ == "__main__":
    main()