## Problem Statement

You create Instagram Reels content and want to cross-post them to YouTube as Shorts to grow your channel — but today that means manually downloading the video, reformatting it, writing a description, picking hashtags and keywords, and uploading through YouTube Studio. That's tedious, repetitive, and you have to research trending metadata yourself every time. InstaYT eliminates that entire workflow: paste a Reels link (or drop a video file), and the app handles the conversion, the AI-generated trending metadata, and the upload to your personal YouTube channel — with you staying in control of what actually gets published.

## Solution

InstaYT is a locally-hosted, Docker Compose full-stack application (FastAPI backend + React frontend) that runs on your machine. The backend is the deterministic skeleton: it receives a video (from an Instagram Reel URL downloaded via yt-dlp, or a directly uploaded file), validates it, runs FFmpeg to convert it to YouTube Shorts spec (vertical 9:16 with blurred-background pillarbox padding, trimmed to ≤60 seconds via a UI trim control), and orchestrates the AI and upload steps. The stochastic leaf is Google Gemini (free-tier, Google AI Studio API): it receives extracted frames plus the user's niche hint to generate the full metadata package — title, description, hashtags, keyword tags, and a category suggestion.

The user reviews and edits the AI-generated metadata in the React UI (built with Tailwind CSS + shadcn/ui) before confirming the upload. The backend then calls the YouTube Data API v3 with a standard OAuth 2.0 browser-based flow (one-time consent, refresh token stored in an encrypted local file) to publish the video as a Short on the user's personal channel. Upload failures are surfaced immediately with a manual retry option. Past uploads are shown in a history dashboard with status and YouTube links.

All secrets — OAuth refresh tokens and the Gemini API key (entered once in the app's settings UI) — are encrypted using a machine-derived key (hardware ID + salt). Data is persisted in a local SQLite database. FFmpeg is bundled inside the Docker image, so no host installation is required. Only public Instagram Reels URLs are supported. No cloud deployment, no paid APIs.

## User Stories

1. As the app user, I want to paste an Instagram Reel URL and have the video downloaded automatically, so that I don't need to manually save and upload the file.
2. As the app user, I want to upload a video file directly if I already have it, so that I can use InstaYT with any vertical video, not just Instagram content.
3. As the app user, I want to set a trim start/end point when my video exceeds 60 seconds, so that I can choose which segment becomes the Short.
4. As the app user, I want my video automatically converted to 9:16 format with a blurred background, so that it looks professional on YouTube Shorts.
5. As the app user, I want AI to detect the video niche from frames and pre-fill a niche field I can edit, then generate a complete metadata package (title, description, hashtags, keywords, category), so that my Short has trending, relevant metadata without research.
6. As the app user, I want to review and edit all AI-generated metadata before uploading, so that I stay in control of what gets published to my channel.
7. As the app user, I want to connect my Google account once and stay connected, so that future uploads don't require re-authentication.
8. As the app user, I want to see when an upload fails and retry it manually, so that I can recover from network or quota errors without losing my work.
9. As the app user, I want a history of all past uploads with their YouTube links, so that I can track what I've published.
10. As the app user, I want my API keys and tokens stored securely and encrypted, so that my credentials are protected on my local machine.
