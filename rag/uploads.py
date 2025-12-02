from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from rag.embeddings_util import get_embedding
import config

docs = [
    {"id": "KB0015633", 
     "title": "How to get access to a Shared Folder", 
     "category": "Shared Folder Access", 
     "content": "To get access to a shared folder:\n1. Login to New IDM at https://identityservices.teva.corp/identity/.\n2. Click on Request → Request for Others.\n3. Enter the user's name requesting access → click Add → Next.\n4. Search for the folder → ensure folder name matches → click Add to Cart → Next.\n5. Enter justification and Submit for workflow.",
     "language": "en"
    },

    {"id": "KB0015634", 
     "title": "How to Map a Shared Folder", 
     "category": "Shared Folder Mapping", 
     "content": "To map a shared network on Windows 10:\n1. Launch This PC on your computer.\n2. Click on Computer → Map network drive.\n3. Select an unused drive letter → Enter the network share path (example: \\\\servername\\shared folder\\etc.).\n4. Click Finish.",
     "language": "en"
    }
    ,
    
    {
    "id": "KB0027623",
    "title": "Microsoft Teams Not Launching / Slowness / Camera or Audio Issues",
    "category": "Microsoft Teams",
    "content": "If Microsoft Teams is not opening or responding:\n1. If Teams is running, right-click the Teams icon in the taskbar and select Quit.\n2. Press Windows + R to open the Run dialog box.\n3. Enter the following path:\n   %userprofile%\\AppData\\Local\\Packages\\MSTeams_8wekyb3d8bbwe\\LocalCache\\Microsoft\\MSTeams\n4. Delete all files and folders **except** the Backgrounds folder. (DO NOT DELETE the Backgrounds folder.)\n5. Restart Microsoft Teams.\n6. If the issue persists, reinstall Microsoft Teams.",
    "language": "en"
    },
    {
    "id": "KB0015209_E1",
    "title": "Checkpoint VPN - Error 1: Cannot Connect to Gateway",
    "category": "Checkpoint VPN",
    "content": "If Checkpoint VPN shows Error 1: Cannot connect to gateway:\n1. User has no internet connection – instruct the user to verify internet access.\n2. Guide user to test connectivity (open browser / run ping).\n3. If possible, ask the user to switch Wi-Fi network or use a LAN cable.\n4. Try connecting VPN again after ensuring stable internet.",
    "language": "en"
    },
    
    {
    "id": "KB0015209_E2",
    "title": "Checkpoint VPN - Error 2: Authentication to Site Failed",
    "category": "Checkpoint VPN",
    "content": "If authentication to VPN site fails and user's Radius is set to None:\n1. Log into RSA console.\n2. Navigate to Identity → Users.\n3. Change Identity Source to the user’s domain (TevaOneDomain → TevaCOP).\n4. Search the user by username.\n5. Click on User ID → Dashboard.\n6. Click on Authentication Settings.\n7. Change User RADIUS Profile to TEVAUSER (for Teva PC or Citrix / VDI / External users).\n8. Click Save.\n9. Guide user to reconnect VPN.\n10. If it fails again, proceed to Error 3 resolution.",
    "language": "en"
    },
    
    {
    "id": "KB0015209_E3",
    "title": "Checkpoint VPN - Error 3: Wrong Username or Password",
    "category": "Checkpoint VPN",
    "content": "If VPN login fails due to incorrect username or password:\n1. Verify user is typing username and AD password (CGAIE) correctly.\n   Format: Username@DomainName\n   Example: l.sareli@teva.corp\n2. Validate the AD password.\n3. Check if the user's account is locked → follow KB0010254.\n4. After correction, ask user to attempt VPN login again.",
    "language": "en"
    }

]

# Generate embeddings
for doc in docs:
    doc["embedding"] = get_embedding(doc["content"])

# Connect to your index
search_client = SearchClient(
    endpoint=config.AZURE_SEARCH_ENDPOINT,
    index_name=config.AZURE_SEARCH_INDEX,
    credential=AzureKeyCredential(config.AZURE_SEARCH_KEY)
)

# Upload
result = search_client.upload_documents(documents=docs)
print("Upload result:", result)
