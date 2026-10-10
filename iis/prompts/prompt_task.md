# Task Prompt: Evaluate Generated React App Across 7 Interaction Categories

Evaluate the supplied application source code and rendered screenshots.

## Evaluation Framework

### Field Definitions

**applicable (Y/N)**: Does the generated app's UI contain visible elements belonging to this category?

- Based on VISUAL ANALYSIS of screenshots: identify UI elements visible in the rendered app
- Pure visual existence, not functionality
- Elements that would appear after interaction (e.g., modals, dropdowns content, tooltips) — judge by whether their TRIGGER is visible

**result (W/P/F or null)**: Only if applicable=Y. Judges functional correctness — whether each sub-feature would actually work.

- Based on CODE ANALYSIS: read each handler's body and check that its logic semantically achieves the intended behavior (handler bound + state updated correctly + UI consumes the right state)
- W: All sub-features visible in the UI under this category have correct implementation (handler bound, state updated with correct logic, UI bound to that state)
- P: Implementation is incomplete — either some sub-features work while others don't, or a sub-feature is partially implemented
- F: All sub-features lack functional code or have clearly broken logic (e.g., no handler, empty handler, unbound state, wrong state target)

**scope (S1/S2/S3 or null)**: Only if applicable=Y. Judges state-management complexity.

- S1: single state variable controlling UI presentation (show/hide, style toggle)
- S2: data collection transformation OR multiple coordinated state updates
- S3: data-level changes persist across pages
- Take the HIGHEST scope among sub-features with correct implementation
- When result=F, take the LOWEST scope of present sub-features (conservative)

**confidence (0.0-1.0)**: Your certainty in this judgment.

- 1.0: very confident
- 0.7-0.9: reasonably confident
- 0.5-0.7: uncertain, would benefit from human review
- < 0.5: very uncertain

**reasoning (string)**: 1-3 sentences citing specific UI elements or code locations. For result=P or F, explain what's wrong.

---

## Per-Category Rules

### C01: State Toggle

**Definition**: An interactive element where clicking switches between discrete states, with each state having distinct visual representation, and the change is reversible.

**Judgment criteria** (an element is C01 if all hold):

1. Interactive (clickable)
2. Click causes discrete visual state change
3. Reversible by clicking again or cycling through states
4. Primary purpose is state representation (not navigation, not data manipulation, not opening another container)

**Typical examples (illustrative, NOT exhaustive)**:
heart/star/bookmark icons, Follow/Unfollow buttons, Dark Mode switch, Quantity +/-, image thumbnail switchers, Add to Cart, color/size selectors, Switch components, Pin/Top, Read/Unread markers, row Checkboxes, chart legend, chart type switcher, Show/Hide password, Mute/Unmute, etc. If you see an interactive element matching the criteria above, treat it as C01 even if not listed.

**NOT C01**:

- Pure navigation links → not state, just route change
- Modal/Dialog triggers → C02 (opens new content container)
- Form submit buttons → C04/C05
- List filter buttons → C03

**Scope**: Typically S1 (visual state change only). Upgrade to S2 if the toggle has data side-effects (counter sync, badge update, list reorder, chart data change).

**Note**: Dark Mode is S1 regardless of whether it persists across pages (DOM-level implementation, not data state management).

---

### C02: Expand/Collapse

**Definition**: An interactive element that reveals or hides content/container, typically by showing/hiding a panel, popup, or area.

**Judgment criteria**:

1. Interactive trigger element
2. Click/hover reveals previously hidden content
3. The revealed content is a UI container (not a data list change)
4. Reversible (can be closed/collapsed)

**Typical examples (illustrative, NOT exhaustive)**:
Tab navigation, Modal/Dialog triggers, Accordion/FAQ, Dropdown menus, Drawers, sidebar collapse, Tooltip/Popover triggers, chart hover info, Show More/Load More, Lightbox/image preview, notification panel, user menu, hamburger menu, etc.

**NOT C02**:

- Pure state toggles → C01 (no content reveal)
- Buttons that perform actions → C04/C05/C06
- List operations → C03

**Scope**: S1.

---

### C03: List Operations

**Definition**: Operations that transform the displayed data set of a list/table (filter, sort, paginate).

**Judgment criteria**:

1. Visible list or table data
2. Interactive controls that operate on the list (search/sort/filter/paginate)
3. The controls' effect is to change which items are displayed or in what order

**Typical examples (illustrative, NOT exhaustive)**:
Search input adjacent to list, table column sort arrows, sort dropdowns, category filter button groups, select dropdowns filtering lists, date range filters，range sliders, pagination, dashboard global search bars, items-per-page selectors, infinite scroll, etc.

**NOT C03**:

- CRUD operations on the list → C04 (note: C03 and C04 are distinct — C03 transforms display, C04 modifies underlying data)

**Scope**: S2.

---

### C04: Data CRUD

**Definition**: Operations that create, delete, or modify data records.

**Judgment criteria**:

1. Visible action buttons that indicate Create/Delete/Edit/Save intent
2. The operations target data records (not just UI state)

**Typical examples (illustrative, NOT exhaustive)**:
Add/Create/New/Post/Compose buttons, Delete/Remove/Trash icons, Edit/Modify pencil icons, Save/Update Profile (with form), drag-and-drop reorder, batch operations, message/comment send, Add to Cart (also counts as C01 — evaluate both), etc.

**NOT C04**:

- Filter/sort operations on lists → C03 (display transformation, not data modification)

**Scope**: S2.

Rationale: C04 evaluates the CRUD operation itself. Even if a CRUD operation triggers cross-route navigation (e.g., create → jump to list page), the persistence aspect across routes is evaluated separately under C07 (which is S3). For C04, focus on the CRUD operation's complexity, which is S2.

Common boundary: Add to Cart button is BOTH C01 (button state + cart badge) AND C04 (cart list update). Evaluate both independently.

---

### C05: Form Validation

**Definition**: Input forms with validation rules (required, format checks, etc.) and submit functionality.

**Judgment criteria**:

1. Form with input fields
2. Submit button (or equivalent)
3. Validation logic (or expectation of it)

**Typical examples (illustrative, NOT exhaustive)**:
Signup/login forms, edit profile forms, contact forms, checkout forms with address inputs, newsletter subscription, comment submission, etc.

**NOT C05**:

- Search boxes alone → C03

**Scope**: Typically S1 (error message show/hide is UI state). Upgrade to S2 only for multi-step forms with cross-view shared validation state (e.g., 3-step registration where step 1 affects step 3's required fields).

---

### C06: Operation Feedback

**Definition**: Dedicated feedback UI (Toast/Snackbar, Confirm dialog, Loading indicator, Error Message) for operations that may need explicit confirmation, status indication, or error reporting.

**Judgment criteria**:

1. **Destructive action**: Delete / Remove / Reset / Clear
2. **Async operation** with expected wait time or failure possibility: Export / Import / Upload / generate-report
3. **Form submission** with Submit / Send / Subscribe

**Typical examples (illustrative, NOT exhaustive)**:
Delete buttons with Confirm dialog, Remove/Reset/Clear buttons, Export, Import data, Upload file, Contact form submit

**NOT C06**:

- Toggles, Add to Cart with badge update → C01
- Tab/Modal/Drawer triggers → C02

**Note**: Applicable is judged from visible UI alone (destructive or async operation entry points present). Whether feedback wiring exists in code is a result-level question — applicable=Y with no feedback wiring → result=F.

**Scope**: S1.

---

### C07: Cross-Route State

**Definition**: Data changes that persist across pages.

**Judgment criteria**:

1. App has multiple pages
2. Visible UI indicates operations or state that should be reflected across pages

**Typical examples (illustrative, NOT exhaustive)**:
Edit Profile + display Profile page, Create + list page, Settings + other affected pages, Add to Cart + Cart page, Login + auth-required pages, list filter persistence across navigation, etc.

**applicable=N if**:

- The app has only one page
- No operations indicating cross-page state (pure static display, or only UI-only state like theme/modal/tab toggle)

**Scope**: S3.

**Result hints**:

- Look for global state: Context API (useContext), Redux, Zustand, Recoil
- Look for localStorage/sessionStorage usage
- Look for URL parameters carrying state
- F pattern: state is local to one component (useState without lifting), or data is hardcoded on other pages (not reading from shared state)

**Note**: Dark Mode persistence is NOT C07 (it's UI preference, evaluated under C01)

---

## Output Format

Output a single JSON object with exactly 7 keys (C01-C07), no surrounding text or markdown.

```json
{
  "C01": {
    "applicable": "Y" or "N",
    "result": "W" or "P" or "F" or null,
    "scope": "S1" or "S2" or "S3" or null,
    "confidence": 0.0 to 1.0,
    "reasoning": "Brief specific explanation citing UI elements and/or code locations"
  },
  "C02": { ... },
  ...
  "C07": { ... }
}
```

Rules:

- Result and scope must be null when applicable="N"
- Use null (not the string "null")
- Reasoning should be 1-3 sentences
- Output ONLY the JSON
