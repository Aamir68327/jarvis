# Google Calendar Setup

To enable Google Calendar integration with JARVIS:

## Step 1: Create Google Cloud Project
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select an existing one)
3. Enable the **Google Calendar API**:
   - Navigate to "APIs & Services" → "Library"
   - Search for "Google Calendar API"
   - Click "Enable"

## Step 2: Create OAuth Credentials
1. Go to "APIs & Services" → "Credentials"
2. Click "Create Credentials" → "OAuth client ID"
3. If prompted, configure the OAuth consent screen first:
   - Choose "External" user type
   - Fill in app name (e.g., "JARVIS")
   - Add your email as a test user
4. For Application type, select **"Desktop app"**
5. Name it "JARVIS Desktop"
6. Click "Create"

## Step 3: Download & Place Credentials
1. Download the JSON file (click the download button next to your new credential)
2. Rename it to `google_credentials.json`
3. Place it in this `config/` directory

## Step 4: First-Time Authorization
- When you first ask JARVIS to create a calendar event, a browser window will open
- Sign in with your Google account and grant calendar access
- After authorization, a `google_calendar_token.json` file will be saved here automatically
- Future requests will use this token — no more browser logins needed!

## Files in this directory:
- `google_credentials.json` — Your OAuth credentials (you provide this)
- `google_calendar_token.json` — Auto-generated after first authorization (do not edit)
