"""Examples and prerequisites for the optional Tools view."""

TOOLS = (
    ("Workstation", "List files", "files .", "Readable local folder", "File names from the selected folder"),
    ("Workstation", "System information", "system status", "Local operating system", "Memory and disk usage"),
    ("Workstation", "Folder change check", "check folder .", "Readable local folder", "One comparison with the last saved scan"),
    ("Workstation", "Clipboard check", "clipboard sentry", "Clipboard access", "A one-time summary of the clipboard"),
    ("Daily actions", "Create a reminder", "remind 10m | Stretch", "Running Zeno for the dashboard", "A due reminder you can acknowledge"),
    ("Daily actions", "Distance estimate", "route Seattle to Portland", "Location lookup", "Straight-line distance between two places"),
    ("Daily actions", "Weather", "weather Seattle", "Internet", "Weather report for the requested location"),
    ("Content", "Video notes", "watch and learn ", "YouTube URL and readable captions or video", "Saved notes with the source coverage shown"),
    ("Content", "Website draft", "build a website for ", "Topic; provider optional for a template", "An HTML file and its preview status"),
    ("Content", "Promo slideshow", "promo reel ", "Title; FFmpeg for MP4", "An MP4 or clearly labeled PNG slides"),
    ("Content", "Office document", "office doc Sample | Draft notes", "python-docx", "A saved .docx file"),
    ("Business", "Store suggestions", "store suggestions", "WooCommerce for live data", "Sampled inventory and order findings or an unavailable status"),
    ("Business", "Store orders", "orders", "WooCommerce credentials", "Current orders returned by WooCommerce"),
    ("Business", "Ad budget calculator", "ad plan 50 0.5 1", "Budget, cost per click, and click-through rate", "Estimated clicks and impressions"),
    ("Business", "Paper portfolio", "paper portfolio", "Local simulator", "Simulated cash and positions"),
    ("Devices", "Android status", "phone status", "ADB and an authorized Android device", "Device information or setup instructions"),
    ("Devices", "Smart-home states", "home list", "Home Assistant credentials", "Readable device states"),
    ("Devices", "Circuit reference", "circuit DHT11 to Arduino Uno", "Supported board and component", "Suggested wiring and starter code"),
    ("Integrations", "Email inbox", "mail inbox", "IMAP credentials", "Recent message headers"),
    ("Integrations", "Spotify search", "spotify search jazz", "Spotify credentials", "Track search results"),
    ("Integrations", "MCP server list", "mcp servers", "Configured MCP servers", "Configured servers and launch commands"),
    ("Developer", "Code summary", "code summary .", "Readable local source files", "A summary of source files and symbols"),
    ("Developer", "Git status", "git check .", "Git checkout and Git installed", "Branch and working-tree status"),
    ("Developer", "Skill draft", "skill draft ", "Configured AI provider", "Reviewable Python draft"),
    ("Developer", "Repair proposals", "repair proposals", "Failures recorded in activity", "An approval to review a proposed repair"),
)


def catalog() -> list[dict]:
    fields = ("group", "label", "example", "requires", "result")
    return [dict(zip(fields, entry)) for entry in TOOLS]
