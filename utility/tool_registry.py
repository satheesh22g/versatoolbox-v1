"""Product catalog shared by the toolbox and workspace pages."""

from convertor.image_catalog import TOOLS as IMAGE_OPERATIONS

WORKSPACES = (
    ('Utilities and Documents', (
        {'url': '/qr/', 'name': 'QR Studio', 'description': 'Create QR codes.', 'keywords': 'barcode url wifi', 'color': '#a78bfa', 'icon': 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h3v3h4v4h-7z', 'login': False},
        {'url': '/convertor/', 'name': 'Document Studio', 'description': 'Convert between images, PDF, and Word.', 'keywords': 'jpg jpeg docx pdf convert', 'color': '#f87171', 'icon': 'M5 3h10l4 4v14H5zM8 17l3-4 2 2 2-3 2 5', 'login': False},
        {'url': '/images/', 'name': 'Image Studio', 'description': 'Crop, resize, convert and prepare images.', 'keywords': 'photo picture jpeg png webp', 'color': '#a78bfa', 'icon': 'M3 4h18v16H3zM4 17l5-5 3 3 4-6 4 6M7 8h1', 'login': False},
    )),
    ('Personal and Lifestyle', (
        {'url': '/food/', 'name': 'Food Explorer', 'description': 'Discover nearby food with community QHV ratings.', 'keywords': 'restaurant local quality hygiene value food qhv', 'color': '#fb923c', 'icon': 'M6 3v6a3 3 0 0 0 6 0V3M9 3v18m10 0V3c-3 2-4 5-4 9h4', 'login': False},
        {'url': '/trips/', 'name': 'Trip Planner', 'description': 'Organize itineraries, bookings and travel spending.', 'keywords': 'travel trip packing maps itinerary', 'color': '#38bdf8', 'icon': 'M3 8h18v12H3zM8 8V4h8v4M3 13h18m-9 0v2', 'login': True},
        {'url': '/subscriptions/', 'name': 'Subscription Tracker', 'description': 'Forecast renewals and track confirmed payments.', 'keywords': 'recurring payment reminders subscription', 'color': '#2dd4bf', 'icon': 'M4 7h16v12H4zM4 11h16M8 15h4M8 4h8', 'login': True},
        {'url': '/expenses/', 'name': 'Money Manager', 'description': 'Record and review expenses.', 'keywords': 'transactions expense spending', 'color': '#4ade80', 'icon': 'M3 6h17v14H3zM3 6l13-3v3m4 5h-6v4h6', 'login': True},
        {'url': '/calories/', 'name': 'Nutrition Tracker', 'description': 'Track portions, calories, and macros.', 'keywords': 'food calorie diet', 'color': '#fb923c', 'icon': 'M12 3c1 6 7 7 7 13a7 7 0 0 1-14 0c0-4 3-6 4-9 0 3 1 4 2 4 2-2 2-5 1-8z', 'login': True},
        {'url': '/generate_recipes/', 'name': 'Recipe Studio', 'description': 'Discover meals by ingredient.', 'keywords': 'cooking recipe meal', 'color': '#4ade80', 'icon': 'M6 14a4 4 0 1 1 2-7 4 4 0 0 1 8 0 4 4 0 1 1 2 7v6H6zM6 17h12', 'login': False},
    )),
    ('More tools', (
        {'url': '/panchangam/', 'name': 'Telugu Panchangam', 'description': 'Browse Telugu calendar days and local sun and moon timings.', 'keywords': 'telugu calendar tithi panchang', 'color': '#c084fc', 'icon': 'M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z', 'login': False},
        {'url': '/cricket/', 'name': 'Cricket Scores', 'description': 'Follow matches, scorecards, and commentary.', 'keywords': 'sport india cricket', 'color': '#facc15', 'icon': 'M8 4h8v5a4 4 0 0 1-8 0zM8 6H4v2a4 4 0 0 0 4 4m8-6h4v2a4 4 0 0 1-4 4m-4 1v6m-4 0h8', 'login': False},
        {'url': '/quizzes/', 'name': 'Quiz', 'description': 'Take quizzes and browse the leaderboard.', 'keywords': 'questions scores', 'color': '#a78bfa', 'icon': 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM10 9a2 2 0 1 1 3 2c-1 1-1 1-1 2m0 3h.01', 'login': True},
    )),
)

TOOLS = {tool["url"]: tool for _, tools in WORKSPACES for tool in tools}


# Child links share the workspace identity and supply breadcrumb titles.
CHILDREN = {
    '/images/': tuple((f'/images/{key}/', name) for key, name, _, _ in IMAGE_OPERATIONS),
    '/convertor/': (
        ('/jpgtopdf/', 'Image to PDF'), ('/pdftojpg/', 'PDF to image'),
        ('/doctopdf/', 'Word to PDF'), ('/convertor/pdf/', 'PDF organization and optimization'),
        ('/pdf-extraction/', 'PDF text extraction'), ('/plagiarism/', 'Document similarity'),
        ('/convertor/compare-text/', 'Compare pasted text'), ('/marks_calculation/', 'Similarity score guide'),
    ),
    '/expenses/': (('/add_expense/', 'Add transaction'), ('/expenses/import/', 'Import CSV'),
                   ('/expenses/budget/', 'Monthly budget'), ('/expenses/goals/new/', 'Savings goal')),
    '/calories/': (('/calories/custom-food/', 'Custom food'), ('/calories/targets/', 'Targets'), ('/calories/history/', 'History')),
    '/generate_recipes/': (('/recipes/', 'My recipes'), ('/recipes/new/', 'Create recipe')),
}



def identify_workspace(path):
    for parent, children in CHILDREN.items():
        for url, name in children:
            if path == url:
                return TOOLS[parent], name
    if path in TOOLS:
        return TOOLS[path], None
    for prefix, parent, label in (
        ('/food/', '/food/', 'Food Explorer'),
        ('/trips/', '/trips/', 'Trip workspace'),
        ('/subscriptions/', '/subscriptions/', 'Subscriptions'),
        ('/expenses/', '/expenses/', 'Transaction details'),
        ('/calories/', '/calories/', 'Food diary'),
        ('/recipes/', '/generate_recipes/', 'Recipe details'),
        ('/cricket/', '/cricket/', 'Match details'),
        ('/quiz/', '/quizzes/', 'Take quiz'), ('/leaderboard/', '/quizzes/', 'Leaderboard'),
        ('/user_scores/', '/quizzes/', 'Scores'), ('/create_quiz/', '/quizzes/', 'Create quiz'),
    ):
        if path.startswith(prefix):
            return TOOLS[parent], label
    return None, None


def navigation_groups():
    groups = []
    for category, entries in WORKSPACES:
        tools = []
        for tool in entries:
            children = CHILDREN.get(tool['url'], ())
            tools.append({**tool, 'children': children,
                          'keywords': ' '.join([tool['keywords'], *(name for _, name in children)])})
        groups.append((category, tools))
    return groups

