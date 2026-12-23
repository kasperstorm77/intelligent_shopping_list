/*!
 * Intelligent Shopping List Cards v3.8.0
 *
 * Three companion Lovelace cards for the `intelligent_shopping_list`
 * custom integration:
 *
 *   custom:intelligent-shopping-list             — the list view
 *   custom:intelligent-shopping-list-quick-add   — quick-add tiles + creator
 *   custom:intelligent-shopping-list-recipes     — recipes + creator
 *
 * Each card takes a `list_id` and stays in sync with the integration's
 * single per-list store. Quick-add tiles and recipes are user-managed
 * directly from their respective cards (the configuration only carries
 * appearance options — there are no item lists in YAML).
 *
 * Texts: every user-facing string comes from I18N (da, en). A card's
 * language is its own `language` option, else the list's language (set in
 * the integration's options), else the viewer's Home Assistant language.
 * Every text option (headings, labels, placeholders…) overrides its
 * translated default when set.
 */

const CARD_VERSION = "3.8.1";
const WS_DOMAIN = "intelligent_shopping_list";

const TYPE_LIST = "intelligent-shopping-list";
const TYPE_QUICK_ADD = "intelligent-shopping-list-quick-add";
const TYPE_RECIPES = "intelligent-shopping-list-recipes";

const EDITOR_LIST = `${TYPE_LIST}-editor`;
const EDITOR_QUICK_ADD = `${TYPE_QUICK_ADD}-editor`;
const EDITOR_RECIPES = `${TYPE_RECIPES}-editor`;

console.info(
  `%c INTELLIGENT-SHOPPING-LIST %c v${CARD_VERSION} `,
  "color:#fff;background:#03a9f4;font-weight:700",
  "color:#fff;background:#555;font-weight:700"
);

// `<ha-icon-picker>` is a built-in HA element (the same searchable icon
// dropdown HA's own dashboard editor uses), but it lives in the lazily-
// loaded card-helpers bundle. Kick that load off immediately so the
// element is registered by the time a user opens an edit form.
(async () => {
  if (customElements.get("ha-icon-picker")) return;
  try {
    if (window.loadCardHelpers) await window.loadCardHelpers();
  } catch (e) { /* ignore */ }
})();

/* ------------------------------------------------------------------ */
/*  Shared helpers                                                     */
/* ------------------------------------------------------------------ */

const COLOR_CHOICES = [
  "primary", "accent", "red", "pink", "purple", "deep-purple", "indigo",
  "blue", "light-blue", "cyan", "teal", "green", "light-green", "lime",
  "yellow", "amber", "orange", "deep-orange", "brown", "grey", "blue-grey",
  "black", "white", "disabled",
];

const DISPLAY_ORDERS = ["manual", "alpha_asc", "alpha_desc", "none"];
const LANGUAGES = ["auto", "da", "en"];

/* ------------------------------------------------------------------ */
/*  Translations                                                       */
/*  `{name}` placeholders are filled by tr(); any other braces (e.g.   */
/*  {count} in count_template) are left for the caller.                */
/* ------------------------------------------------------------------ */

const I18N = {
  da: {
    // text options' defaults — list card
    count_template: "**{count}** ting på listen lige nu",
    list_heading: "På listen",
    add_placeholder: "Tilføj en ting…",
    add_button_label: "Tilføj",
    remove_label: "Fjern",
    empty_list_text: "Listen er tom.",
    clear_completed_label: "Tøm gennemførte",
    ai_sort_label: "AI-sortering",
    // text options' defaults — quick-add / recipes
    qa_heading: "Hurtigt tilføj",
    qa_empty_text: "Ingen hurtig-tilføj-emner endnu — klik på blyant-ikonet for at tilføje.",
    rc_heading: "Opskrifter",
    rc_empty_text: "Ingen opskrifter endnu — klik på blyant-ikonet for at oprette.",
    // list card
    rename_hint: "Klik for at omdøbe",
    drag_title: "Træk for at flytte",
    drag_aria: "Træk for at flytte (piletaster flytter op/ned)",
    err_backend_missing: "Intelligent Shopping List backend ikke fundet. Genstart Home Assistant for at indlæse den nye version af integrationen.",
    err_list_missing: "Listen '{list}' findes ikke. Tilføj integrationen via Indstillinger → Enheder & tjenester.",
    err_list_load: "Kunne ikke indlæse listen '{list}': {msg}.",
    err_no_list: "Der er ikke valgt en liste. Vælg en i kortets indstillinger (list_id).",
    err_unauthorized: "ingen adgang",
    err_timeout: "Home Assistant svarede ikke i tide",
    err_connection_lost: "forbindelsen til Home Assistant blev afbrudt",
    needs_restart_move: "Flytning kræver den nye version af integrationen — genstart Home Assistant.",
    unknown_error: "ukendt fejl",
    // AI sort
    ai_title: "Sortér listen med AI efter grupperne for {key}",
    ai_sorted: "Sorteret efter {key}.",
    ai_sorted_unmatched: "Sorteret efter {key} — {n} uden gruppe er lagt sidst.",
    ai_failed: "AI-sortering fejlede: {msg}",
    needs_restart_ai: "AI-sortering kræver den nye version af integrationen — genstart Home Assistant.",
    ai_err_not_configured: "OpenRouter AI er ikke sat op: Indstillinger → Enheder & tjenester → Intelligent Shopping List → Tilføj → OpenRouter AI.",
    ai_err_unknown_key: "nøglen '{key}' findes ikke i OpenRouter-opsætningen",
    ai_err_busy: "AI-sortering kører allerede for denne liste",
    ai_err_timeout: "OpenRouter svarede ikke i tide",
    ai_err_cannot_connect: "kunne ikke kontakte OpenRouter",
    ai_err_invalid_auth: "OpenRouter afviste API-nøglen",
    ai_err_no_credits: "OpenRouter-kontoen har ikke flere kreditter",
    ai_err_rate_limited: "OpenRouter: for mange forespørgsler — prøv igen om lidt",
    ai_err_openrouter_error: "fejl hos OpenRouter ({detail})",
    ai_err_bad_response: "kunne ikke læse AI-modellens svar",
    ai_err_integrity: "afbrudt — listen blev ikke ændret",
    // undo
    undo_none: "Intet at fortryde",
    undo_title: "Fortryd {what} ({count} i historikken)",
    undo_latest: "seneste handling",
    undo_done: "Fortrudt: {what}.",
    undo_gone: "Kunne ikke fortryde {what} — varen findes ikke længere.",
    undo_failed: "Fortryd fejlede: {msg}",
    undo_nothing: "Der er intet at fortryde.",
    needs_restart_undo: "Fortryd kræver den nye version af integrationen — genstart Home Assistant.",
    u_complete: "afkrydsning af {name}",
    u_uncomplete: "fjernet afkrydsning af {name}",
    u_rename: "omdøbning af {name} til {new_name}",
    u_edit: "ændring af {name}",
    u_quick_add: "hurtig-tilføj af {name}",
    u_quick_add_increment: "hurtig-tilføj af {name} ({new_name_raw})",
    u_recipe: "opskriften {label} ({items})",
    u_add_many: "{items} tilføjet",
    items_one: "{n} vare",
    items_other: "{n} varer",
    // tile boards
    edit: "Rediger",
    delete: "Slet",
    cancel: "Fortryd",
    add: "Tilføj",
    save: "Gem",
    create: "Opret",
    name_required: "Navn *",
    icon: "Ikon",
    color: "Farve",
    qa_name_ph: "Fx Mælk",
    rc_name_ph: "Fx Pasta Carbonara",
    new_recipe: "Ny opskrift",
    ingredients_label: "Ingredienser (én pr. linje)",
    ingredients_ph: "Pasta\nBacon\nÆg\nParmesan",
    recipe_count: "{n} ting",
    // editors
    ed_list: "Liste",
    ed_unknown: "ukendt",
    ed_no_lists: "Der er ingen lister endnu. Opret en under Indstillinger → Enheder & tjenester → Tilføj integration → Intelligent Shopping List.",
    ed_title: "Titel",
    ed_language: "Sprog",
    lang_auto: "Automatisk (listens sprog, ellers Home Assistants)",
    lang_da: "Dansk",
    lang_en: "English",
    ed_sec_display: "Visning",
    ed_sec_texts: "Tekster og sprog",
    ed_sec_icons: "Ikoner og farver",
    ed_texts_help: "Tomme felter bruger standardteksten.",
    ed_display_order: "Sortering",
    order_manual: "Manuel (træk for at flytte)",
    order_alpha_asc: "A → Å",
    order_alpha_desc: "Å → A",
    order_none: "Som modtaget",
    ed_hide_completed: "Skjul gennemførte",
    ed_show_count: "Vis tæller",
    ed_show_undo: "Vis fortryd-knap",
    ed_clear_completed: "Vis \"tøm gennemførte\"-knap",
    ed_list_heading: "Overskrift",
    ed_count_template: "Tæller ({count} = antal)",
    ed_add_placeholder: "Tekst i tilføj-feltet",
    ed_add_button_label: "Tilføj-knap (værktøjstip)",
    ed_remove_label: "Fjern-knap (værktøjstip)",
    ed_empty_list_text: "Når listen er tom",
    ed_clear_completed_label: "Tøm gennemførte-knap",
    ed_list_heading_icon: "Overskrift",
    ed_add_button_icon: "Tilføj",
    ed_remove_icon: "Fjern",
    ed_undo_icon: "Fortryd",
    ed_clear_completed_icon: "Tøm gennemførte",
    ed_clear_completed_color: "Tøm gennemførte: farve",
    ed_ai_section: "AI-sortering (OpenRouter)",
    ed_ai_about: "Valgfrit. Nøgler, grupper og model sættes op ét sted for alle lister.",
    ed_ai_open: "Åbn integrationen",
    ed_ai_sort: "Vis knappen \"AI-sortering\"",
    ed_ai_sort_key: "Nøgle",
    ed_ai_sort_label: "Knappens tekst",
    ed_ai_sort_icon: "Knappens ikon",
    ed_ai_hint_restart: "AI-sortering kræver den nye version af integrationen — genstart Home Assistant.",
    ed_ai_hint_error: "Kunne ikke hente AI-opsætningen.",
    ed_ai_hint_not_configured: "OpenRouter AI er ikke sat op endnu. Åbn integrationen, og vælg Tilføj → OpenRouter AI.",
    ed_ai_hint_no_keys: "Der er ingen nøgler endnu. Tilføj dem i indstillingerne for OpenRouter AI.",
    ed_ai_hint_groups: "Grupper: {groups}.",
    ed_ai_hint_order: "Rækkefølgen kan kun ses med sortering Manuel eller Som modtaget.",
    ed_heading: "Overskrift",
    ed_heading_icon: "Overskrift",
    ed_columns: "Kolonner",
    ed_default_icon: "Standardikon",
    ed_default_color: "Standardfarve",
    ed_empty_text: "Når der ikke er nogen",
    ed_allow_edit: "Vis blyant-knap til redigering",
    ed_skip_duplicates: "Spring varer over, der allerede er på listen",
    // card picker
    picker_list_name: "Intelligent Shopping List",
    picker_list_desc: "Indkøbsliste med fortryd og valgfri AI-sortering.",
    picker_quick_add_name: "Intelligent Shopping List – hurtigt tilføj",
    picker_quick_add_desc: "Felter, der tilføjer en vare til listen med ét tryk.",
    picker_recipes_name: "Intelligent Shopping List – opskrifter",
    picker_recipes_desc: "Felter, der tilføjer alle ingredienser i en opskrift på én gang.",
    // colours (Home Assistant's own names for them)
    "color_primary": "Primær",
    "color_accent": "Accent",
    "color_red": "Rød",
    "color_pink": "Lyserød",
    "color_purple": "Lilla",
    "color_deep-purple": "Mørkelilla",
    "color_indigo": "Indigo",
    "color_blue": "Blå",
    "color_light-blue": "Lyseblå",
    "color_cyan": "Cyan",
    "color_teal": "Blågrøn",
    "color_green": "Grøn",
    "color_light-green": "Lysegrøn",
    "color_lime": "Lime",
    "color_yellow": "Gul",
    "color_amber": "Rav",
    "color_orange": "Orange",
    "color_deep-orange": "Dyb orange",
    "color_brown": "Brun",
    "color_grey": "Grå",
    "color_blue-grey": "Blågrå",
    "color_black": "Sort",
    "color_white": "Hvid",
    "color_disabled": "Deaktiveret",
  },
  en: {
    count_template: "**{count}** items on the list right now",
    list_heading: "On the list",
    add_placeholder: "Add an item…",
    add_button_label: "Add",
    remove_label: "Remove",
    empty_list_text: "The list is empty.",
    clear_completed_label: "Clear completed",
    ai_sort_label: "AI sort",
    qa_heading: "Quick add",
    qa_empty_text: "No quick-add items yet — click the pencil icon to add some.",
    rc_heading: "Recipes",
    rc_empty_text: "No recipes yet — click the pencil icon to create one.",
    rename_hint: "Click to rename",
    drag_title: "Drag to move",
    drag_aria: "Drag to move (arrow keys move up/down)",
    err_backend_missing: "Intelligent Shopping List backend not found. Restart Home Assistant to load the new version of the integration.",
    err_list_missing: "The list '{list}' does not exist. Add it under Settings → Devices & services.",
    err_list_load: "Could not load the list '{list}': {msg}.",
    err_no_list: "No list is selected. Choose one in the card's settings (list_id).",
    err_unauthorized: "access denied",
    err_timeout: "Home Assistant did not answer in time",
    err_connection_lost: "the connection to Home Assistant was lost",
    needs_restart_move: "Moving items needs the new version of the integration — restart Home Assistant.",
    unknown_error: "unknown error",
    ai_title: "Sort the list with AI by the groups for {key}",
    ai_sorted: "Sorted by {key}.",
    ai_sorted_unmatched: "Sorted by {key} — {n} without a group were put last.",
    ai_failed: "AI sort failed: {msg}",
    needs_restart_ai: "AI sort needs the new version of the integration — restart Home Assistant.",
    ai_err_not_configured: "OpenRouter AI is not set up: Settings → Devices & services → Intelligent Shopping List → Add → OpenRouter AI.",
    ai_err_unknown_key: "the key '{key}' is not in the OpenRouter settings",
    ai_err_busy: "an AI sort is already running for this list",
    ai_err_timeout: "OpenRouter did not answer in time",
    ai_err_cannot_connect: "could not reach OpenRouter",
    ai_err_invalid_auth: "OpenRouter rejected the API key",
    ai_err_no_credits: "the OpenRouter account has no credits left",
    ai_err_rate_limited: "OpenRouter: too many requests — try again shortly",
    ai_err_openrouter_error: "OpenRouter reported an error ({detail})",
    ai_err_bad_response: "could not read the AI model's answer",
    ai_err_integrity: "aborted — the list was not changed",
    undo_none: "Nothing to undo",
    undo_title: "Undo {what} ({count} in history)",
    undo_latest: "last action",
    undo_done: "Undone: {what}.",
    undo_gone: "Could not undo {what} — the item no longer exists.",
    undo_failed: "Undo failed: {msg}",
    undo_nothing: "There is nothing to undo.",
    needs_restart_undo: "Undo needs the new version of the integration — restart Home Assistant.",
    u_complete: "checking off {name}",
    u_uncomplete: "unchecking {name}",
    u_rename: "renaming {name} to {new_name}",
    u_edit: "change of {name}",
    u_quick_add: "quick add of {name}",
    u_quick_add_increment: "quick add of {name} ({new_name_raw})",
    u_recipe: "the recipe {label} ({items})",
    u_add_many: "{items} added",
    items_one: "{n} item",
    items_other: "{n} items",
    edit: "Edit",
    delete: "Delete",
    cancel: "Cancel",
    add: "Add",
    save: "Save",
    create: "Create",
    name_required: "Name *",
    icon: "Icon",
    color: "Colour",
    qa_name_ph: "E.g. Milk",
    rc_name_ph: "E.g. Pasta carbonara",
    new_recipe: "New recipe",
    ingredients_label: "Ingredients (one per line)",
    ingredients_ph: "Pasta\nBacon\nEggs\nParmesan",
    recipe_count: "{n} items",
    ed_list: "List",
    ed_unknown: "unknown",
    ed_no_lists: "There are no lists yet. Create one under Settings → Devices & services → Add integration → Intelligent Shopping List.",
    ed_title: "Title",
    ed_language: "Language",
    lang_auto: "Automatic (the list's language, else Home Assistant's)",
    lang_da: "Dansk",
    lang_en: "English",
    ed_sec_display: "Display",
    ed_sec_texts: "Texts and language",
    ed_sec_icons: "Icons and colours",
    ed_texts_help: "Empty fields use the default text.",
    ed_display_order: "Sort order",
    order_manual: "Manual (drag to move)",
    order_alpha_asc: "A → Z",
    order_alpha_desc: "Z → A",
    order_none: "As received",
    ed_hide_completed: "Hide completed",
    ed_show_count: "Show counter",
    ed_show_undo: "Show undo button",
    ed_clear_completed: "Show \"clear completed\" button",
    ed_list_heading: "Heading",
    ed_count_template: "Counter ({count} = number)",
    ed_add_placeholder: "Text in the add field",
    ed_add_button_label: "Add button (tooltip)",
    ed_remove_label: "Remove button (tooltip)",
    ed_empty_list_text: "When the list is empty",
    ed_clear_completed_label: "Clear completed button",
    ed_list_heading_icon: "Heading",
    ed_add_button_icon: "Add",
    ed_remove_icon: "Remove",
    ed_undo_icon: "Undo",
    ed_clear_completed_icon: "Clear completed",
    ed_clear_completed_color: "Clear completed: colour",
    ed_ai_section: "AI sort (OpenRouter)",
    ed_ai_about: "Optional. Keys, groups and model are set up in one place for all lists.",
    ed_ai_open: "Open the integration",
    ed_ai_sort: "Show the \"AI sort\" button",
    ed_ai_sort_key: "Key",
    ed_ai_sort_label: "Button text",
    ed_ai_sort_icon: "Button icon",
    ed_ai_hint_restart: "AI sort needs the new version of the integration — restart Home Assistant.",
    ed_ai_hint_error: "Could not load the AI settings.",
    ed_ai_hint_not_configured: "OpenRouter AI is not set up yet. Open the integration and choose Add → OpenRouter AI.",
    ed_ai_hint_no_keys: "There are no keys yet. Add them in the settings of OpenRouter AI.",
    ed_ai_hint_groups: "Groups: {groups}.",
    ed_ai_hint_order: "The order is only visible with sort order Manual or As received.",
    ed_heading: "Heading",
    ed_heading_icon: "Heading",
    ed_columns: "Columns",
    ed_default_icon: "Default icon",
    ed_default_color: "Default colour",
    ed_empty_text: "When there are none",
    ed_allow_edit: "Show pencil button for editing",
    ed_skip_duplicates: "Skip items that are already on the list",
    // card picker
    picker_list_name: "Intelligent Shopping List",
    picker_list_desc: "Shopping list with undo and optional AI sorting.",
    picker_quick_add_name: "Intelligent Shopping List – quick add",
    picker_quick_add_desc: "Tiles that add an item to the list with one tap.",
    picker_recipes_name: "Intelligent Shopping List – recipes",
    picker_recipes_desc: "Tiles that add all the ingredients of a recipe at once.",
    // colours (Home Assistant's own names for them)
    "color_primary": "Primary",
    "color_accent": "Accent",
    "color_red": "Red",
    "color_pink": "Pink",
    "color_purple": "Purple",
    "color_deep-purple": "Deep purple",
    "color_indigo": "Indigo",
    "color_blue": "Blue",
    "color_light-blue": "Light blue",
    "color_cyan": "Cyan",
    "color_teal": "Teal",
    "color_green": "Green",
    "color_light-green": "Light green",
    "color_lime": "Lime",
    "color_yellow": "Yellow",
    "color_amber": "Amber",
    "color_orange": "Orange",
    "color_deep-orange": "Deep orange",
    "color_brown": "Brown",
    "color_grey": "Grey",
    "color_blue-grey": "Blue grey",
    "color_black": "Black",
    "color_white": "White",
    "color_disabled": "Disabled",
  },
};

/** Translate `key` for `lang` (falls back to English, then the key). */
const tr = (lang, key, vars) => {
  let s = I18N[lang]?.[key] ?? I18N.en[key] ?? key;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v ?? ""));
  }
  return s;
};

/** First explicit, supported language among the candidates (else null). */
const pickLang = (...candidates) => {
  for (const c of candidates) {
    const l = String(c || "").toLowerCase().split(/[-_]/)[0];
    if (l && l !== "auto" && I18N[l]) return l;
  }
  return null;
};

// Backends before 3.7.0 don't report a list language; their cards only
// ever spoke Danish, so a list without one stays Danish (matches the 1.2
// config-entry migration). Keeps cards unchanged while HA still runs an
// older backend after an update, until it restarts.
const LEGACY_LIST_LANGUAGE = "da";

/** The viewer's Home Assistant language, also before a card has its `hass`. */
const hassLang = (hass) => {
  const h = hass || document.querySelector("home-assistant")?.hass;
  return pickLang(h?.locale?.language, h?.language) || "en";
};

/** A colour's translated name; other values (e.g. a hex code) as they are. */
const colorName = (lang, color) =>
  COLOR_CHOICES.includes(color) ? tr(lang, `color_${color}`) : color;

const shorten = (s, limit = 40) => {
  const t = String(s ?? "").trim();
  return t.length <= limit ? t : `${t.slice(0, limit - 1)}…`;
};

const escapeAttr = (s) =>
  String(s ?? "").replace(/&/g, "&amp;").replace(/"/g, "&quot;");

const escapeHtml = (s) =>
  String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

const escapeText = (s) =>
  // Safe for textarea content / HTML attribute strings.
  String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;");

const sortItems = (items, order) => {
  // "manual" and "none" both keep the persisted order; only "manual"
  // enables drag-to-reorder in the list card.
  if (order === "none" || order === "manual") return items;
  const dir = order === "alpha_desc" ? -1 : 1;
  return [...items].sort(
    (a, b) =>
      dir *
      (a.summary || "").localeCompare(b.summary || "", undefined, {
        sensitivity: "base",
        numeric: true,
      })
  );
};

const renderMarkdownInline = (text) =>
  escapeHtml(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");

// Nearest scrollable ancestor, crossing shadow-DOM boundaries (HA nests
// cards several shadow roots deep). Falls back to the document scroller.
const findScrollParent = (el) => {
  let node = el;
  while (node) {
    node = node.assignedSlot || node.parentNode || node.host;
    if (!node || node === document) break;
    if (node.nodeType !== 1) continue;
    const oy = getComputedStyle(node).overflowY;
    if (/(auto|scroll|overlay)/.test(oy) && node.scrollHeight > node.clientHeight) {
      return node;
    }
  }
  return document.scrollingElement || document.documentElement;
};

/** The lists the integration has: [{list_id, name, language, count}]. */
const fetchLists = async (hass) => {
  const lists = await hass.connection.sendMessagePromise({ type: `${WS_DOMAIN}/lists` });
  return Array.isArray(lists) ? lists : [];
};

/** A newly added card starts on the first list instead of on an error. */
const stubConfig = async (hass) => {
  try {
    return { list_id: (await fetchLists(hass))[0]?.list_id || "" };
  } catch (e) {
    return { list_id: "" };
  }
};

// The editors are built on HA's own <ha-form>, which is loaded on demand.
// Asking a built-in card for its editor is what pulls it in.
const createEditor = async (tag) => {
  if (!customElements.get("ha-form")) {
    try {
      const helpers = await window.loadCardHelpers();
      const card = await helpers.createCardElement({ type: "entities", entities: [] });
      await card.constructor.getConfigElement();
    } catch (e) {
      console.warn("isl editor: could not preload ha-form", e);
    }
  }
  return document.createElement(tag);
};

/* ------------------------------------------------------------------ */
/*  Shared base class                                                  */
/* ------------------------------------------------------------------ */

class IslBaseCard extends HTMLElement {
  constructor() {
    super();
    this._unsub = null;
    this._unsubPromise = null;
    this._lastListId = null;
    this._snap = {
      items: [], quick_add: [], recipes: [],
      undo: { count: 0, next: null }, language: null,
    };
    this._snapReceived = false;
    this._rendered = false;
    this._renderedLang = null;
  }

  /* ----- Language / texts ----- */

  _lang() {
    return pickLang(this._config?.language, this._snap?.language) || hassLang(this._hass);
  }

  _t(key, vars) { return tr(this._lang(), key, vars); }

  /** Config text keys → I18N keys for their defaults (per card type). */
  _textDefaults() { return {}; }

  /** A text option: the configured value, else its translated default. */
  _txt(key) {
    const v = this._config?.[key];
    if (typeof v === "string" && v !== "") return v;
    return this._t(this._textDefaults()[key] || key);
  }

  /** Translated text for a failed request; the full error is in the console. */
  _errText(e) {
    const code = e?.code ?? e?.error?.code;
    // home-assistant-js-websocket reports a lost connection as code 3.
    const key = `err_${code === 3 ? "connection_lost" : code}`;
    if (["err_unauthorized", "err_timeout", "err_connection_lost"].includes(key)) {
      return this._t(key);
    }
    return this._t("unknown_error") + (code ? ` (${code})` : "");
  }

  /** What OpenRouter itself said, e.g. "HTTP 503: overloaded". */
  _errDetail(e) {
    return (e?.translation_placeholders || e?.error?.translation_placeholders)?.detail
      || e?.message || "?";
  }

  /* ----- Card lifecycle ----- */

  setConfig(config) {
    if (!config) throw new Error(tr(hassLang(), "err_no_list"));
    let listId = config.list_id;
    if (!listId && typeof config.entity === "string" && config.entity) {
      const parts = config.entity.split(".");
      listId = parts.length === 2 ? parts[1] : config.entity;
    }
    if (!listId) {
      throw new Error(tr(pickLang(config.language) || hassLang(this._hass), "err_no_list"));
    }
    this._config = this._normalizeConfig({ ...config, list_id: listId });
    this._render();
  }

  _normalizeConfig(config) {
    return config;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    if (this._config.list_id !== this._lastListId) {
      this._lastListId = this._config.list_id;
      this._subscribe();
    }
    if (!this._rendered) this._render();
  }

  connectedCallback() {
    if (this._config && this._hass && !this._unsub && !this._unsubPromise) {
      this._subscribe();
    }
  }

  disconnectedCallback() {
    this._teardown();
  }

  /* ----- WebSocket plumbing ----- */

  _teardown() {
    if (this._unsub) {
      try { this._unsub(); } catch (e) { /* ignore */ }
      this._unsub = null;
    }
    this._unsubPromise = null;
  }

  _subscribe() {
    this._teardown();
    if (!this._hass || !this._config?.list_id) return;
    this._unsubPromise = this._hass.connection
      .subscribeMessage(
        (msg) => {
          this._snap = {
            items: Array.isArray(msg?.items) ? msg.items : [],
            quick_add: Array.isArray(msg?.quick_add) ? msg.quick_add : [],
            recipes: Array.isArray(msg?.recipes) ? msg.recipes : [],
            // null = backend older than 3.6.0 (no undo support).
            undo: msg?.undo && typeof msg.undo === "object" ? msg.undo : null,
            language: typeof msg?.language === "string"
              ? msg.language
              : (msg && !("language" in msg) ? LEGACY_LIST_LANGUAGE : null),
          };
          this._snapReceived = true;
          // The list's language can change the card's texts: rebuild then.
          if (this._rendered && this._lang() !== this._renderedLang) this._render();
          else this._onSnapshot();
        },
        { type: `${WS_DOMAIN}/subscribe`, list_id: this._config.list_id }
      )
      .then((unsub) => { this._unsub = unsub; })
      .catch((err) => {
        console.error("isl subscribe failed", err);
        const code = err?.code || err?.error?.code;
        let msg;
        if (code === "unknown_command") {
          msg = this._t("err_backend_missing");
        } else if (code === "not_found") {
          msg = this._t("err_list_missing", { list: this._config.list_id });
        } else {
          msg = this._t("err_list_load", { list: this._config.list_id, msg: this._errText(err) });
        }
        this._renderError(msg);
      });
  }

  _send(type, payload = {}) {
    if (!this._hass || !this._config?.list_id) return Promise.resolve();
    return this._hass.connection.sendMessagePromise({
      type: `${WS_DOMAIN}/${type}`,
      list_id: this._config.list_id,
      ...payload,
    });
  }

  _renderError(message) {
    this.innerHTML = `
      <ha-card>
        <div style="padding:16px;color:var(--error-color)">
          ${escapeHtml(message)}
        </div>
      </ha-card>`;
    this._rendered = false;
  }

  /* ----- Subclass hooks ----- */
  _onSnapshot() { /* override */ }
  _render() { /* override */ }
}

/* ------------------------------------------------------------------ */
/*  Shared CSS for tile boards (quick-add + recipes)                   */
/* ------------------------------------------------------------------ */

const TILE_BOARD_STYLES = `
  .isl-card-root { display: flex; flex-direction: column; gap: 12px; padding: 16px; }
  .isl-board-head {
    display: flex; align-items: center; gap: 8px;
    font-weight: 600; font-size: 1rem;
    color: var(--primary-text-color);
    border-bottom: 1px solid var(--divider-color);
    padding-bottom: 6px;
  }
  .isl-board-head ha-icon { --mdc-icon-size: 20px; color: var(--primary-color); }
  .isl-board-head .spacer { flex: 1; }
  .isl-icon-btn {
    background: transparent; border: 1px solid transparent;
    color: var(--secondary-text-color);
    cursor: pointer; border-radius: 6px;
    width: 32px; height: 32px;
    display: inline-flex; align-items: center; justify-content: center;
  }
  .isl-icon-btn:hover { color: var(--primary-color); border-color: var(--divider-color); }
  .isl-icon-btn ha-icon { --mdc-icon-size: 18px; }
  .isl-icon-btn.active { color: var(--primary-color); border-color: var(--primary-color); }

  .isl-empty {
    color: var(--secondary-text-color); font-style: italic;
    padding: 6px 0;
  }

  .isl-grid { display: grid; gap: 8px; }
  .isl-tile {
    position: relative;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: 12px;
    padding: 12px 8px; cursor: pointer;
    display: flex; flex-direction: column;
    align-items: center; gap: 6px;
    color: var(--primary-text-color);
    transition: background 0.15s, border-color 0.15s, transform 0.05s;
  }
  .isl-tile:hover { background: var(--secondary-background-color); }
  .isl-tile:active { transform: scale(0.97); }
  .isl-tile ha-icon {
    --mdc-icon-size: 28px;
    color: var(--isl-tile-color, var(--primary-color));
  }
  .isl-tile-name { font-size: 0.85rem; text-align: center; line-height: 1.1; font-weight: 500; }
  .isl-tile-sub  { font-size: 0.72rem; color: var(--secondary-text-color); }

  .isl-tile-actions {
    position: absolute; top: 4px; right: 4px;
    display: flex; gap: 2px;
  }
  .isl-tile-actions button {
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: 999px;
    width: 22px; height: 22px;
    display: inline-flex; align-items: center; justify-content: center;
    cursor: pointer; color: var(--secondary-text-color);
    padding: 0;
  }
  .isl-tile-actions button:hover { color: var(--primary-color); }
  .isl-tile-actions button.delete:hover { color: var(--error-color); }
  .isl-tile-actions ha-icon { --mdc-icon-size: 14px; }

  .isl-add-tile {
    border-style: dashed;
    color: var(--secondary-text-color);
    background: transparent;
  }
  .isl-add-tile ha-icon { color: var(--secondary-text-color); }

  /* Inline editor / form */
  .isl-form {
    display: flex; flex-direction: column; gap: 8px;
    padding: 10px;
    border: 1px solid var(--divider-color);
    border-radius: 10px;
    background: var(--secondary-background-color);
  }
  .isl-form label { display: flex; flex-direction: column; gap: 2px; flex: 1; }
  .isl-form label > span {
    font-size: 0.75rem; color: var(--secondary-text-color);
  }
  .isl-form input[type="text"],
  .isl-form select,
  .isl-form textarea {
    background: var(--card-background-color);
    color: var(--primary-text-color);
    border: 1px solid var(--divider-color);
    border-radius: 6px; padding: 6px 8px; font-size: 0.9rem;
    outline: none; font-family: inherit;
  }
  .isl-form input:focus, .isl-form select:focus, .isl-form textarea:focus {
    border-color: var(--primary-color);
  }
  .isl-form-row { display: flex; gap: 8px; }
  .isl-form-row > label { min-width: 0; }
  .isl-form-actions { display: flex; gap: 8px; justify-content: flex-end; }
  .isl-form-actions .spacer { flex: 1; }
  .isl-btn {
    border: 1px solid var(--divider-color);
    background: var(--card-background-color);
    color: var(--primary-text-color);
    border-radius: 8px; padding: 6px 12px;
    font-size: 0.85rem; cursor: pointer;
  }
  .isl-btn:hover { background: var(--secondary-background-color); }
  .isl-btn.primary {
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    border-color: var(--primary-color);
  }
  .isl-btn.danger {
    color: var(--error-color); border-color: var(--error-color);
  }
  .isl-form textarea {
    min-height: 80px; resize: vertical;
    font-family: var(--code-font-family, monospace);
  }
`;

/* ------------------------------------------------------------------ */
/*  List card                                                          */
/* ------------------------------------------------------------------ */

const LIST_DEFAULTS = {
  list_id: "",
  title: "",
  hide_completed: true,
  display_order: "manual",
  show_count: true,
  // "auto" = the list's language, else the viewer's HA language.
  language: "auto",
  // Text options: "" = the translated default (see I18N).
  count_template: "",
  list_heading: "",
  list_heading_icon: "mdi:format-list-checks",
  add_placeholder: "",
  add_button_icon: "mdi:plus",
  add_button_label: "",
  remove_icon: "mdi:close",
  remove_label: "",
  empty_list_text: "",
  clear_completed: true,
  clear_completed_label: "",
  clear_completed_icon: "mdi:broom",
  clear_completed_color: "orange",
  // AI sort (OpenRouter, configured in the integration's options). When
  // on and a key is chosen, an "AI sort - <key>" button sits top-right.
  ai_sort: false,
  ai_sort_key: "",
  ai_sort_label: "",
  ai_sort_icon: "mdi:creation",
  // Undo button (top-right): last 10 completions, renames, quick-adds and
  // recipe adds on this list, kept by the backend for all cards/devices.
  show_undo: true,
  undo_icon: "mdi:undo",
};

class IntelligentShoppingListCard extends IslBaseCard {
  static getConfigElement() { return createEditor(EDITOR_LIST); }
  static getStubConfig(hass) { return stubConfig(hass); }

  constructor() {
    super();
    this._editingUid = null;
    this._drag = null;
    this._pendingRender = false;
    this._visibleUids = [];
    this._aiBusy = false;
    this._aiResize = null;
    this._undoBusy = false;
  }

  _normalizeConfig(config) {
    return { ...LIST_DEFAULTS, ...config };
  }

  disconnectedCallback() {
    if (this._drag) this._dragEnd(false);
    this._aiResize?.disconnect();
    this._aiResize = null;
    super.disconnectedCallback();
  }

  _canReorder() {
    return this._config?.display_order === "manual";
  }

  _textDefaults() {
    return {
      count_template: "count_template",
      list_heading: "list_heading",
      add_placeholder: "add_placeholder",
      add_button_label: "add_button_label",
      remove_label: "remove_label",
      empty_list_text: "empty_list_text",
      clear_completed_label: "clear_completed_label",
      ai_sort_label: "ai_sort_label",
    };
  }

  getCardSize() {
    const base = this._config?.show_count ? 2 : 1;
    const list = Math.min(8, Math.max(2, this._snap.items.length));
    const clear = this._config?.clear_completed ? 1 : 0;
    return base + list + clear;
  }

  _onSnapshot() {
    this._renderList();
    this._renderCount();
    this._renderUndo();
  }

  _addItem(name) {
    const trimmed = (name || "").trim();
    if (!trimmed) return;
    this._send("add", { summary: trimmed }).catch((e) =>
      console.error("isl add failed", e)
    );
  }

  _toggle(item) {
    const newStatus =
      item.status === "completed" ? "needs_action" : "completed";
    this._send("update", { uid: item.uid, status: newStatus }).catch((e) =>
      console.error("isl update failed", e)
    );
  }

  _remove(item) {
    this._send("remove", { uid: item.uid }).catch((e) =>
      console.error("isl remove failed", e)
    );
  }

  _renameItem(item, newSummary) {
    const trimmed = (newSummary || "").trim();
    if (!trimmed || trimmed === item.summary) return;
    this._send("update", { uid: item.uid, summary: trimmed }).catch((e) =>
      console.error("isl rename failed", e)
    );
  }

  _clearCompleted() {
    this._send("clear_completed").catch((e) =>
      console.error("isl clear failed", e)
    );
  }

  /* ----- AI sort ----- */

  _aiEnabled() {
    return !!(this._config?.ai_sort && String(this._config.ai_sort_key || "").trim());
  }

  _setAiBusy(busy) {
    this._aiBusy = busy;
    const btn = this.querySelector('[data-isl="ai-sort"]');
    if (!btn) return;
    btn.disabled = busy;
    btn.classList.toggle("busy", busy);
    const icon = btn.querySelector("ha-icon");
    if (icon) icon.setAttribute("icon", busy ? "mdi:loading" : (this._config?.ai_sort_icon || "mdi:creation"));
  }

  async _aiSort() {
    if (this._aiBusy || !this._aiEnabled()) return;
    const key = String(this._config.ai_sort_key).trim();
    this._setAiBusy(true);
    try {
      // The backend reorders and pushes a fresh snapshot to every card.
      const res = await this._send("ai_sort", { key });
      if (res && typeof res.sorted === "number") {
        this._notify(
          res.unmatched
            ? this._t("ai_sorted_unmatched", { key, n: res.unmatched })
            : this._t("ai_sorted", { key })
        );
      }
    } catch (e) {
      console.error("isl ai_sort failed", e);
      const code = e?.code || e?.error?.code;
      if (code === "unknown_command") {
        this._notify(this._t("needs_restart_ai"));
      } else {
        const known = code && I18N.en[`ai_err_${code}`];
        const msg = known
          ? this._t(`ai_err_${code}`, { key, detail: this._errDetail(e) })
          : this._errText(e);
        this._notify(code === "not_configured" ? msg : this._t("ai_failed", { msg }));
      }
    } finally {
      this._setAiBusy(false);
    }
  }

  /* ----- Undo ----- */

  _undoEnabled() {
    return this._config?.show_undo !== false;
  }

  /** Human text for an undo entry from the backend ({action, name, …}). */
  _undoWhat(info) {
    if (!info) return this._t("undo_latest");
    if (typeof info === "string") return info; // 3.6.0 backend sent text
    const n = Number(info.count) || 0;
    const key = `u_${info.action}`;
    if (!I18N.en[key]) return this._t("undo_latest");
    return this._t(key, {
      name: `"${shorten(info.name)}"`,
      new_name: `"${shorten(info.new_name)}"`,
      new_name_raw: shorten(info.new_name),
      label: `"${shorten(info.label)}"`,
      items: this._t(n === 1 ? "items_one" : "items_other", { n }),
    });
  }

  _renderUndo() {
    const btn = this.querySelector('[data-isl="undo"]');
    if (!btn) return;
    const info = this._snap.undo;
    let title;
    if (info === null) {
      // Backend without undo (HA not restarted after an update): say so
      // and let a click explain it, instead of a silently dead button.
      btn.disabled = this._undoBusy;
      title = this._t("needs_restart_undo");
    } else {
      const count = Number(info?.count) || 0;
      btn.disabled = this._undoBusy || count === 0;
      title = count
        ? this._t("undo_title", { what: this._undoWhat(info.next), count })
        : this._t("undo_none");
    }
    btn.setAttribute("title", title);
    btn.setAttribute("aria-label", title);
  }

  async _undo() {
    if (this._undoBusy) return;
    if (this._snap.undo === null) {
      this._notify(this._t("needs_restart_undo"));
      return;
    }
    if (!(Number(this._snap.undo?.count) > 0)) return;
    this._undoBusy = true;
    this._renderUndo();
    try {
      const res = await this._send("undo");
      if (res) {
        const what = this._undoWhat(res.undone);
        this._notify(
          res.applied ? this._t("undo_done", { what }) : this._t("undo_gone", { what })
        );
      }
    } catch (e) {
      console.error("isl undo failed", e);
      const code = e?.code || e?.error?.code;
      this._notify(
        code === "unknown_command"
          ? this._t("needs_restart_undo")
          : code === "nothing_to_undo"
            ? this._t("undo_nothing")
            : this._t("undo_failed", { msg: this._errText(e) })
      );
    } finally {
      this._undoBusy = false;
      this._renderUndo();
    }
  }

  _wireTopActions() {
    this._aiResize?.disconnect();
    this._aiResize = null;
    const bar = this.querySelector('[data-isl="top-actions"]');
    if (!bar) return;
    const ai = this.querySelector('[data-isl="ai-sort"]');
    if (ai) ai.addEventListener("click", () => this._aiSort());
    const undo = this.querySelector('[data-isl="undo"]');
    if (undo) undo.addEventListener("click", () => this._undo());
    // Reserve room on the right of the top rows so nothing runs under the
    // buttons; tracks the bar's real width (label length, font, theme).
    const root = bar.parentElement;
    const apply = () => {
      if (bar.offsetWidth) {
        root.style.setProperty("--isl-top-pad", `${bar.offsetWidth + 8}px`);
      }
    };
    if (window.ResizeObserver) {
      this._aiResize = new ResizeObserver(apply);
      this._aiResize.observe(bar);
    }
    apply();
    this._setAiBusy(this._aiBusy);
    this._renderUndo();
  }

  /* ----- Reordering ----- */

  _notify(message) {
    this.dispatchEvent(new CustomEvent("hass-notification", {
      detail: { message }, bubbles: true, composed: true,
    }));
  }

  /** Move `uid` directly before `beforeUid` (null = end of list). */
  _move(uid, beforeUid) {
    // Optimistic local reorder — mirrors ListManager.move_item — so the
    // row does not snap back while the round-trip is in flight.
    const items = this._snap.items;
    const moving = items.find((i) => i.uid === uid);
    if (moving) {
      const rest = items.filter((i) => i.uid !== uid);
      let idx = beforeUid ? rest.findIndex((i) => i.uid === beforeUid) : -1;
      if (idx < 0) idx = rest.length;
      rest.splice(idx, 0, moving);
      this._snap = { ...this._snap, items: rest };
    }
    this._pendingRender = false;
    this._renderList();
    this._send("move", { uid, before_uid: beforeUid ?? null }).catch((e) => {
      console.error("isl move failed", e);
      const code = e?.code || e?.error?.code;
      if (code === "unknown_command") {
        this._notify(this._t("needs_restart_move"));
      }
      this._subscribe(); // resync the canonical order from the backend
    });
  }

  _keyboardMove(uid, dir) {
    const order = this._visibleUids;
    const i = order.indexOf(uid);
    const j = i + dir;
    if (i < 0 || j < 0 || j >= order.length) return;
    const before = dir < 0 ? order[j] : (order[j + 1] ?? null);
    this._move(uid, before);
    const h = this.querySelector(
      `.isl-row[data-uid="${CSS.escape(uid)}"] [data-isl-action="drag"]`
    );
    if (h) h.focus();
  }

  _wireDrag(handle, row) {
    // Pointer Events give one code path for mouse, touch and pen.
    // `touch-action: none` on the handle (CSS) stops the browser from
    // claiming the gesture for scrolling / pull-to-refresh.
    handle.addEventListener("pointerdown", (e) => this._dragStart(e, handle, row));
    // Belt and braces for WebViews that don't fully honour touch-action.
    handle.addEventListener(
      "touchmove",
      (e) => { if (this._drag) e.preventDefault(); },
      { passive: false }
    );
    handle.addEventListener("contextmenu", (e) => e.preventDefault());
    handle.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
      e.preventDefault();
      this._keyboardMove(row.getAttribute("data-uid"), e.key === "ArrowUp" ? -1 : 1);
    });
  }

  _dragStart(e, handle, row) {
    if (this._drag) return;
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault();
    const list = row.parentElement;
    const rect = row.getBoundingClientRect();
    const d = {
      pointerId: e.pointerId,
      handle, row, list,
      uid: row.getAttribute("data-uid"),
      grab: e.clientY - rect.top,
      y: e.clientY,
      startOrder: [...list.querySelectorAll(".isl-row")].map((r) =>
        r.getAttribute("data-uid")
      ),
      scroller: findScrollParent(list),
      raf: 0,
    };
    d.onMove = (ev) => {
      if (ev.pointerId !== d.pointerId) return;
      ev.preventDefault();
      d.y = ev.clientY;
      this._dragUpdate();
    };
    d.onUp = (ev) => {
      if (ev.pointerId !== d.pointerId) return;
      this._dragEnd(ev.type === "pointerup");
    };
    d.tick = () => {
      this._dragAutoScroll();
      d.raf = requestAnimationFrame(d.tick);
    };
    this._drag = d;
    // Track the pointer on the window (capture phase) rather than relying on
    // pointer capture: capture is silently dropped whenever the captured
    // element is re-parented, and some HA containers stop propagation.
    try { handle.setPointerCapture(e.pointerId); } catch (_) { /* ignore */ }
    window.addEventListener("pointermove", d.onMove, { capture: true, passive: false });
    window.addEventListener("pointerup", d.onUp, true);
    window.addEventListener("pointercancel", d.onUp, true);
    row.classList.add("isl-row--dragging");
    list.classList.add("isl-list--dragging");
    d.raf = requestAnimationFrame(d.tick);
  }

  _dragUpdate() {
    const d = this._drag;
    if (!d) return;
    const { row, list } = d;
    // Swap with any neighbour whose midpoint the pointer has crossed.
    // Always move the *neighbour*, never the dragged row: re-parenting the
    // dragged row detaches its handle, which releases pointer capture.
    for (let moved = true; moved; ) {
      moved = false;
      const prev = row.previousElementSibling;
      const next = row.nextElementSibling;
      if (prev?.classList.contains("isl-row")) {
        const r = prev.getBoundingClientRect();
        if (d.y < r.top + r.height / 2) {
          list.insertBefore(prev, row.nextElementSibling);
          moved = true;
          continue;
        }
      }
      if (next?.classList.contains("isl-row")) {
        const r = next.getBoundingClientRect();
        if (d.y > r.top + r.height / 2) {
          list.insertBefore(next, row);
          moved = true;
        }
      }
    }
    // Make the row follow the pointer, clamped to the list's bounds.
    row.style.transform = "";
    const natural = row.getBoundingClientRect().top;
    const lr = list.getBoundingClientRect();
    const top = Math.min(
      Math.max(d.y - d.grab, lr.top),
      lr.bottom - row.offsetHeight
    );
    row.style.transform = `translateY(${top - natural}px)`;
  }

  _dragAutoScroll() {
    const d = this._drag;
    if (!d) return;
    const docScroller = d.scroller === (document.scrollingElement || document.documentElement);
    let top = 0;
    let bottom = window.innerHeight;
    if (!docScroller) {
      const r = d.scroller.getBoundingClientRect();
      top = Math.max(top, r.top);
      bottom = Math.min(bottom, r.bottom);
    }
    const edge = Math.min(80, (bottom - top) * 0.15);
    let dy = 0;
    if (d.y < top + edge) dy = -Math.ceil(((top + edge - d.y) / edge) * 16);
    else if (d.y > bottom - edge) dy = Math.ceil(((d.y - (bottom - edge)) / edge) * 16);
    if (!dy) return;
    if (docScroller) window.scrollBy(0, dy);
    else d.scroller.scrollTop += dy;
    this._dragUpdate();
  }

  _dragEnd(commit) {
    const d = this._drag;
    if (!d) return;
    this._drag = null;
    cancelAnimationFrame(d.raf);
    window.removeEventListener("pointermove", d.onMove, true);
    window.removeEventListener("pointerup", d.onUp, true);
    window.removeEventListener("pointercancel", d.onUp, true);
    try { d.handle.releasePointerCapture(d.pointerId); } catch (_) { /* ignore */ }
    d.row.style.transform = "";
    d.row.classList.remove("isl-row--dragging");
    d.list.classList.remove("isl-list--dragging");

    const order = [...d.list.querySelectorAll(".isl-row")].map((r) =>
      r.getAttribute("data-uid")
    );
    if (commit && order.join("\n") !== d.startOrder.join("\n")) {
      const i = order.indexOf(d.uid);
      this._move(d.uid, order[i + 1] ?? null);
    } else {
      // Restore the canonical order and apply any snapshot deferred mid-drag.
      this._pendingRender = false;
      this._renderList();
    }
    this._renderCount();
  }

  _render() {
    if (!this._config) return;
    if (this._drag) this._dragEnd(false);
    const cfg = this._config;
    this._renderedLang = this._lang();

    this.innerHTML = `
      <ha-card>
        <style>${this._styles()}</style>
        <div class="isl-card-root${this._aiEnabled() || this._undoEnabled() ? " isl-top-on" : ""}">
          ${cfg.title ? `<div class="isl-title">${escapeHtml(cfg.title)}</div>` : ""}
          <div class="isl-count" data-isl="count"></div>

          <div class="isl-board-head">
            <ha-icon icon="${escapeAttr(cfg.list_heading_icon)}"></ha-icon>
            <span>${escapeHtml(this._txt("list_heading"))}</span>
          </div>
          <div class="isl-add-row">
            <input
              type="text"
              class="isl-input"
              data-isl="input"
              placeholder="${escapeAttr(this._txt("add_placeholder"))}"
              autocomplete="off"
            />
            <button class="isl-add-btn" data-isl="add" title="${escapeAttr(this._txt("add_button_label"))}">
              <ha-icon icon="${escapeAttr(cfg.add_button_icon)}"></ha-icon>
            </button>
          </div>
          <div class="isl-list" data-isl="list"></div>

          <div data-isl="clear-section" style="display:${cfg.clear_completed ? "" : "none"}">
            <button class="isl-clear" data-isl="clear">
              <ha-icon icon="${escapeAttr(cfg.clear_completed_icon)}"></ha-icon>
              <span>${escapeHtml(this._txt("clear_completed_label"))}</span>
            </button>
          </div>
          ${this._aiEnabled() || this._undoEnabled() ? `
            <div class="isl-top-actions" data-isl="top-actions">
              ${this._undoEnabled() ? `
                <button type="button" class="isl-undo-btn" data-isl="undo" disabled
                  title="${escapeAttr(this._t("undo_none"))}" aria-label="${escapeAttr(this._t("undo_none"))}">
                  <ha-icon icon="${escapeAttr(cfg.undo_icon || "mdi:undo")}"></ha-icon>
                </button>` : ""}
              ${this._aiEnabled() ? `
                <button type="button" class="isl-ai-btn" data-isl="ai-sort"
                  title="${escapeAttr(this._t("ai_title", { key: String(cfg.ai_sort_key).trim() }))}">
                  <ha-icon icon="${escapeAttr(cfg.ai_sort_icon || "mdi:creation")}"></ha-icon>
                  <span>${escapeHtml(this._txt("ai_sort_label"))} - ${escapeHtml(String(cfg.ai_sort_key).trim())}</span>
                </button>` : ""}
            </div>` : ""}
        </div>
      </ha-card>
    `;

    const input = this.querySelector('[data-isl="input"]');
    const addBtn = this.querySelector('[data-isl="add"]');
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        const v = input.value;
        input.value = "";
        this._addItem(v);
      }
    });
    addBtn.addEventListener("click", () => {
      const v = input.value;
      input.value = "";
      this._addItem(v);
    });

    if (cfg.clear_completed) {
      this.style.setProperty(
        "--isl-clear-color",
        `var(--${cfg.clear_completed_color}-color, var(--primary-color))`
      );
      this.querySelector('[data-isl="clear"]').addEventListener("click", () =>
        this._clearCompleted()
      );
    }
    this._wireTopActions();

    this._rendered = true;
    this._renderList();
    this._renderCount();
  }

  _renderCount() {
    if (!this._rendered || !this._config?.show_count) return;
    const el = this.querySelector('[data-isl="count"]');
    if (!el) return;
    const count = this._snap.items.filter(
      (i) => i.status !== "completed"
    ).length;
    const text = this._txt("count_template").replace(
      /\{count\}/g, String(count)
    );
    el.innerHTML = renderMarkdownInline(text);
  }

  _renderList() {
    if (!this._rendered) return;
    // Never rebuild the rows under an active drag; apply it when it ends.
    if (this._drag) { this._pendingRender = true; return; }
    const list = this.querySelector('[data-isl="list"]');
    if (!list) return;

    const cfg = this._config;
    let items = this._snap.items;
    if (cfg.hide_completed) {
      items = items.filter((i) => i.status !== "completed");
    }
    items = sortItems(items, cfg.display_order);
    this._visibleUids = items.map((i) => i.uid);
    const draggable = this._canReorder() && items.length > 1;

    if (!items.length) {
      list.innerHTML = `<div class="isl-empty">${escapeHtml(this._txt("empty_list_text"))}</div>`;
      return;
    }

    // If a snapshot push arrives while the user is editing, preserve the
    // half-typed value instead of resetting it to the persisted summary.
    let inflight = null;
    if (this._editingUid) {
      const cur = this.querySelector(
        `.isl-row[data-uid="${CSS.escape(this._editingUid)}"] .isl-summary-input`
      );
      if (cur) inflight = cur.value;
    }

    list.innerHTML = items
      .map((item, idx) => {
        const completed = item.status === "completed";
        const editing = this._editingUid === item.uid;
        const editValue = editing && inflight !== null ? inflight : item.summary || "";
        const summaryHtml = editing
          ? `<input class="isl-summary-input" data-isl-action="rename"
              value="${escapeAttr(editValue)}" autocomplete="off" />`
          : `<div class="isl-summary" data-isl-action="edit"
              title="${escapeAttr(this._t("rename_hint"))}">${escapeHtml(item.summary || "")}</div>`;
        return `
          <div class="isl-row ${completed ? "isl-row--done" : ""}" data-uid="${escapeAttr(
          item.uid
        )}" data-idx="${idx}">
            ${draggable
              ? `<button type="button" class="isl-handle" data-isl-action="drag"
                  title="${escapeAttr(this._t("drag_title"))}" aria-label="${escapeAttr(this._t("drag_aria"))}">
                  <ha-icon icon="mdi:drag-vertical"></ha-icon>
                </button>`
              : ""}
            <label class="isl-check">
              <input type="checkbox" ${completed ? "checked" : ""} data-isl-action="toggle"/>
              <span class="isl-checkmark"></span>
            </label>
            ${summaryHtml}
            <button class="isl-del" data-isl-action="remove" title="${escapeAttr(this._txt("remove_label"))}">
              <ha-icon icon="${escapeAttr(cfg.remove_icon)}"></ha-icon>
            </button>
          </div>
        `;
      })
      .join("");

    list.querySelectorAll(".isl-row").forEach((row) => {
      const uid = row.getAttribute("data-uid");
      const item = this._snap.items.find((i) => i.uid === uid);
      if (!item) return;
      row.querySelector('[data-isl-action="toggle"]')
        .addEventListener("change", () => this._toggle(item));
      const handle = row.querySelector('[data-isl-action="drag"]');
      if (handle) this._wireDrag(handle, row);
      row.querySelector('[data-isl-action="remove"]')
        .addEventListener("click", (e) => {
          e.stopPropagation();
          this._remove(item);
        });
      const summary = row.querySelector('[data-isl-action="edit"]');
      if (summary) {
        summary.addEventListener("click", () => {
          this._editingUid = item.uid;
          this._renderList();
          // focus the freshly-rendered input and select its content
          const input = this.querySelector(
            `.isl-row[data-uid="${CSS.escape(item.uid)}"] .isl-summary-input`
          );
          if (input) {
            input.focus();
            input.select();
          }
        });
      }
      const input = row.querySelector('[data-isl-action="rename"]');
      if (input) {
        const commit = () => {
          this._editingUid = null;
          this._renameItem(item, input.value);
          this._renderList();
        };
        const cancel = () => {
          this._editingUid = null;
          this._renderList();
        };
        input.addEventListener("keydown", (e) => {
          if (e.key === "Enter") { e.preventDefault(); commit(); }
          else if (e.key === "Escape") { e.preventDefault(); cancel(); }
        });
        input.addEventListener("blur", commit);
      }
    });
  }

  _styles() {
    return `
      .isl-title { font-size: 1.2rem; font-weight: 600; }
      .isl-count { color: var(--secondary-text-color); font-size: 0.95rem; }
      .isl-count strong { color: var(--primary-text-color); font-weight: 700; }
      .isl-board-head {
        display: flex; align-items: center; gap: 8px;
        font-weight: 600; font-size: 1rem;
        color: var(--primary-text-color);
        border-bottom: 1px solid var(--divider-color);
        padding-bottom: 6px;
      }
      .isl-board-head ha-icon { --mdc-icon-size: 20px; color: var(--primary-color); }
      .isl-card-root { display: flex; flex-direction: column; gap: 12px; padding: 16px; }
      .isl-add-row { display: flex; gap: 8px; }
      .isl-input {
        flex: 1; background: var(--card-background-color);
        color: var(--primary-text-color);
        border: 1px solid var(--divider-color);
        border-radius: 8px; padding: 8px 12px;
        font-size: 0.95rem; outline: none;
      }
      .isl-input:focus { border-color: var(--primary-color); }
      .isl-add-btn {
        background: var(--primary-color); color: var(--text-primary-color, #fff);
        border: none; border-radius: 8px; width: 40px; cursor: pointer;
        display: inline-flex; align-items: center; justify-content: center;
      }
      .isl-add-btn ha-icon { --mdc-icon-size: 20px; }
      .isl-list { display: flex; flex-direction: column; }
      .isl-empty {
        color: var(--secondary-text-color); font-style: italic; padding: 6px 0;
      }
      .isl-row {
        display: flex; align-items: center; gap: 10px;
        padding: 6px 0; border-bottom: 1px solid var(--divider-color);
      }
      .isl-row:last-child { border-bottom: none; }
      .isl-row--done .isl-summary {
        text-decoration: line-through; color: var(--secondary-text-color);
      }
      .isl-summary {
        flex: 1; word-break: break-word; cursor: text;
        padding: 2px 4px; border-radius: 4px;
      }
      .isl-summary:hover { background: var(--secondary-background-color); }
      .isl-summary-input {
        flex: 1; min-width: 0;
        background: var(--card-background-color);
        color: var(--primary-text-color);
        border: 1px solid var(--primary-color);
        border-radius: 6px;
        padding: 4px 6px;
        font-size: inherit; font-family: inherit;
        outline: none;
      }
      .isl-check {
        display: inline-flex; align-items: center; cursor: pointer; position: relative;
      }
      .isl-check input { opacity: 0; position: absolute; pointer-events: none; }
      .isl-checkmark {
        width: 20px; height: 20px; border-radius: 4px;
        border: 2px solid var(--primary-color);
        display: inline-block; position: relative; background: transparent;
      }
      .isl-check input:checked + .isl-checkmark { background: var(--primary-color); }
      .isl-check input:checked + .isl-checkmark::after {
        content: ""; position: absolute;
        left: 5px; top: 1px; width: 5px; height: 10px;
        border: solid var(--text-primary-color, #fff);
        border-width: 0 2px 2px 0; transform: rotate(45deg);
      }
      .isl-handle {
        flex: none; display: inline-flex; align-items: center; justify-content: center;
        width: 32px; height: 40px; margin: -4px -6px -4px -8px; padding: 0;
        background: transparent; border: none; border-radius: 6px;
        color: var(--secondary-text-color); cursor: grab;
        touch-action: none; user-select: none; -webkit-user-select: none;
        -webkit-touch-callout: none; -webkit-tap-highlight-color: transparent;
      }
      .isl-handle:hover { color: var(--primary-text-color); background: var(--secondary-background-color); }
      .isl-handle:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
      .isl-handle ha-icon { --mdc-icon-size: 20px; pointer-events: none; }
      .isl-list--dragging { user-select: none; -webkit-user-select: none; cursor: grabbing; }
      .isl-list--dragging .isl-handle { cursor: grabbing; }
      .isl-row--dragging {
        position: relative; z-index: 2;
        background: var(--card-background-color);
        box-shadow: 0 4px 14px rgba(0, 0, 0, 0.18);
        border-radius: 8px; border-bottom-color: transparent;
      }
      .isl-del {
        background: transparent; border: none;
        color: var(--secondary-text-color);
        cursor: pointer; padding: 4px; border-radius: 4px;
      }
      .isl-del:hover { color: var(--error-color); background: var(--secondary-background-color); }
      .isl-del ha-icon { --mdc-icon-size: 18px; }
      .isl-clear {
        display: inline-flex; align-items: center; justify-content: center;
        gap: 8px; width: 100%; padding: 10px 12px;
        background: var(--secondary-background-color);
        color: var(--isl-clear-color, var(--primary-color));
        border: 1px solid var(--divider-color);
        border-radius: 12px; cursor: pointer;
        font-size: 0.95rem; font-weight: 500;
      }
      .isl-clear:hover { background: var(--card-background-color); }
      .isl-clear ha-icon { color: var(--isl-clear-color, var(--primary-color)); --mdc-icon-size: 20px; }
      .isl-top-on { position: relative; }
      .isl-top-on > .isl-title,
      .isl-top-on > .isl-count,
      .isl-top-on > .isl-board-head { padding-right: var(--isl-top-pad, 170px); }
      .isl-top-actions {
        position: absolute; top: 12px; right: 16px;
        display: flex; align-items: center; gap: 6px;
        max-width: calc(100% - 32px);
      }
      .isl-undo-btn {
        flex: none; width: 30px; height: 30px; padding: 0;
        display: inline-flex; align-items: center; justify-content: center;
        background: var(--card-background-color);
        color: var(--primary-text-color);
        border: 1px solid var(--divider-color);
        border-radius: 999px; cursor: pointer;
      }
      .isl-undo-btn:hover:not([disabled]) { color: var(--primary-color); border-color: var(--primary-color); }
      .isl-undo-btn:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
      .isl-undo-btn[disabled] { opacity: 0.4; cursor: default; }
      .isl-undo-btn ha-icon { --mdc-icon-size: 18px; }
      .isl-ai-btn {
        display: inline-flex; align-items: center; gap: 6px;
        min-width: 0; height: 30px; box-sizing: border-box; padding: 0 10px;
        background: var(--card-background-color);
        color: var(--primary-color);
        border: 1px solid var(--primary-color);
        border-radius: 999px; cursor: pointer;
        font-family: inherit; font-size: 0.85rem; font-weight: 500;
        white-space: nowrap;
      }
      .isl-ai-btn span { overflow: hidden; text-overflow: ellipsis; }
      .isl-ai-btn:hover { background: var(--secondary-background-color); }
      .isl-ai-btn:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
      .isl-ai-btn[disabled] { cursor: progress; opacity: 0.7; }
      .isl-ai-btn ha-icon { --mdc-icon-size: 16px; flex: none; }
      .isl-ai-btn.busy ha-icon { animation: isl-ai-spin 0.9s linear infinite; }
      @keyframes isl-ai-spin { to { transform: rotate(360deg); } }
    `;
  }
}

/* ------------------------------------------------------------------ */
/*  Quick-add card                                                     */
/* ------------------------------------------------------------------ */

const QUICK_ADD_DEFAULTS = {
  list_id: "",
  language: "auto",
  heading: "",
  heading_icon: "mdi:flash",
  columns: 3,
  default_icon: "mdi:basket-plus",
  default_color: "primary",
  empty_text: "",
  allow_edit: true,
};

class IntelligentShoppingListQuickAddCard extends IslBaseCard {
  static getConfigElement() { return createEditor(EDITOR_QUICK_ADD); }
  static getStubConfig(hass) { return stubConfig(hass); }

  constructor() {
    super();
    this._editing = false;
    this._form = null; // null | "new" | <uid>
  }

  _normalizeConfig(config) {
    const merged = { ...QUICK_ADD_DEFAULTS, ...config };
    merged.columns = Number(merged.columns) || 3;
    return merged;
  }

  getCardSize() {
    return 2 + Math.ceil(this._snap.quick_add.length / (this._config?.columns || 3));
  }

  _textDefaults() { return { heading: "qa_heading", empty_text: "qa_empty_text" }; }

  _onSnapshot() {
    this._renderBoard();
  }

  _addItem(name) {
    const trimmed = (name || "").trim();
    if (!trimmed) return;
    // Quick-add tiles bump a count prefix when the same item is already on
    // the list, so repeated taps go from "Mælk" → "2× Mælk" → "3× Mælk".
    this._send("add_or_increment", { summary: trimmed }).catch((e) =>
      console.error("isl add_or_increment failed", e)
    );
  }

  /* ----- Tile CRUD ----- */

  async _saveNew(form) {
    if (!form.name) return;
    await this._send("quick_add/create", form);
    this._form = null;
    this._renderBoard();
  }

  async _saveEdit(uid, form) {
    if (!form.name) return;
    await this._send("quick_add/update", { uid, ...form });
    this._form = null;
    this._renderBoard();
  }

  async _deleteTile(uid) {
    await this._send("quick_add/remove", { uid });
    this._form = null;
    this._renderBoard();
  }

  /* ----- Render ----- */

  _render() {
    const cfg = this._config;
    this._renderedLang = this._lang();
    this.innerHTML = `
      <ha-card>
        <style>${TILE_BOARD_STYLES}</style>
        <div class="isl-card-root">
          <div class="isl-board-head">
            <ha-icon icon="${escapeAttr(cfg.heading_icon)}"></ha-icon>
            <span>${escapeHtml(this._txt("heading"))}</span>
            <span class="spacer"></span>
            ${cfg.allow_edit ? `
              <button class="isl-icon-btn" data-isl-action="toggle-edit" title="${escapeAttr(this._t("edit"))}">
                <ha-icon icon="mdi:pencil"></ha-icon>
              </button>` : ""}
          </div>
          <div data-isl="board"></div>
        </div>
      </ha-card>
    `;
    this._wireToolbar();
    this._rendered = true;
    this._renderBoard();
  }

  _wireToolbar() {
    const btn = this.querySelector('[data-isl-action="toggle-edit"]');
    if (btn) {
      btn.addEventListener("click", () => {
        this._editing = !this._editing;
        this._form = null;
        btn.classList.toggle("active", this._editing);
        this._renderBoard();
      });
    }
  }

  _renderBoard() {
    if (!this._rendered) return;
    const board = this.querySelector('[data-isl="board"]');
    if (!board) return;
    const cfg = this._config;
    const tiles = this._snap.quick_add;

    if (this._form) {
      board.innerHTML = this._renderFormHtml();
      this._wireForm(board);
      return;
    }

    if (!tiles.length && !this._editing) {
      board.innerHTML = `<div class="isl-empty">${escapeHtml(this._txt("empty_text"))}</div>`;
      return;
    }

    const tileHtml = tiles.map((t, idx) => {
      const color = t.color || cfg.default_color;
      const icon = t.icon || cfg.default_icon;
      return `
        <div class="isl-tile" role="button" tabindex="0" data-uid="${escapeAttr(t.uid)}"
          style="--isl-tile-color: var(--${color}-color, var(--primary-color))">
          <ha-icon icon="${escapeAttr(icon)}"></ha-icon>
          <span class="isl-tile-name">${escapeHtml(t.name)}</span>
          ${this._editing ? `
            <span class="isl-tile-actions">
              <button class="edit" data-isl-action="edit" data-uid="${escapeAttr(t.uid)}" title="${escapeAttr(this._t("edit"))}">
                <ha-icon icon="mdi:pencil"></ha-icon>
              </button>
              <button class="delete" data-isl-action="delete" data-uid="${escapeAttr(t.uid)}" title="${escapeAttr(this._t("delete"))}">
                <ha-icon icon="mdi:close"></ha-icon>
              </button>
            </span>` : ""}
        </div>
      `;
    }).join("");

    const addTile = this._editing ? `
      <div class="isl-tile isl-add-tile" role="button" tabindex="0" data-isl-action="new">
        <ha-icon icon="mdi:plus"></ha-icon>
        <span class="isl-tile-name">${escapeHtml(this._t("add"))}</span>
      </div>` : "";

    board.innerHTML = `
      <div class="isl-grid" style="grid-template-columns: repeat(${cfg.columns}, minmax(0, 1fr))">
        ${tileHtml}${addTile}
      </div>
    `;

    board.querySelectorAll(".isl-tile").forEach((tile) => {
      const uid = tile.getAttribute("data-uid");
      tile.addEventListener("click", (e) => {
        const actionEl = e.target.closest("[data-isl-action]");
        const action = actionEl?.getAttribute("data-isl-action");
        if (action === "edit") {
          e.stopPropagation();
          this._form = uid;
          this._renderBoard();
        } else if (action === "delete") {
          e.stopPropagation();
          this._deleteTile(uid);
        } else if (action === "new") {
          e.stopPropagation();
          this._form = "new";
          this._renderBoard();
        } else if (!this._editing) {
          // tap-to-add to the shopping list
          const tile = this._snap.quick_add.find((t) => t.uid === uid);
          if (tile) this._addItem(tile.name);
        }
      });
    });
  }

  _renderFormHtml() {
    const cfg = this._config;
    const isNew = this._form === "new";
    const tile = isNew
      ? { name: "", icon: "", color: "" }
      : (this._snap.quick_add.find((t) => t.uid === this._form) || { name: "", icon: "", color: "" });
    return `
      <div class="isl-form">
        <div class="isl-form-row">
          <label>
            <span>${escapeHtml(this._t("name_required"))}</span>
            <input type="text" data-form="name" value="${escapeAttr(tile.name)}" placeholder="${escapeAttr(this._t("qa_name_ph"))}" />
          </label>
        </div>
        <div class="isl-form-row">
          <label>
            <span>${escapeHtml(this._t("icon"))}</span>
            <ha-icon-picker data-form="icon"></ha-icon-picker>
          </label>
          <label>
            <span>${escapeHtml(this._t("color"))}</span>
            <select data-form="color">
              <option value="">(${escapeHtml(colorName(this._lang(), cfg.default_color))})</option>
              ${COLOR_CHOICES.map(
                (c) => `<option value="${c}" ${c === (tile.color || "") ? "selected" : ""}>${escapeHtml(colorName(this._lang(), c))}</option>`
              ).join("")}
            </select>
          </label>
        </div>
        <div class="isl-form-actions">
          ${!isNew ? `<button class="isl-btn danger" data-form-action="delete">${escapeHtml(this._t("delete"))}</button>` : ""}
          <span class="spacer"></span>
          <button class="isl-btn" data-form-action="cancel">${escapeHtml(this._t("cancel"))}</button>
          <button class="isl-btn primary" data-form-action="save">${escapeHtml(this._t(isNew ? "add" : "save"))}</button>
        </div>
      </div>
    `;
  }

  _wireForm(root) {
    const cfg = this._config;
    const isNew = this._form === "new";
    const tile = isNew
      ? { icon: "", color: "" }
      : (this._snap.quick_add.find((t) => t.uid === this._form) || {});
    // Seed ha-icon-picker (property-only).
    const iconPicker = root.querySelector('ha-icon-picker[data-form="icon"]');
    if (iconPicker) {
      iconPicker.value = tile.icon || "";
      iconPicker.placeholder = cfg.default_icon;
    }
    const get = (key) => {
      const el = root.querySelector(`[data-form="${key}"]`);
      const v = el?.value;
      return typeof v === "string" ? v.trim() : "";
    };
    const collect = () => ({
      name: get("name"),
      icon: get("icon"),
      color: get("color"),
    });
    root.querySelector('[data-form-action="save"]').addEventListener("click", () => {
      const form = collect();
      if (this._form === "new") this._saveNew(form);
      else this._saveEdit(this._form, form);
    });
    root.querySelector('[data-form-action="cancel"]').addEventListener("click", () => {
      this._form = null;
      this._renderBoard();
    });
    const del = root.querySelector('[data-form-action="delete"]');
    if (del) {
      del.addEventListener("click", () => {
        if (this._form && this._form !== "new") this._deleteTile(this._form);
      });
    }
    root.querySelector('[data-form="name"]').focus();
  }
}

/* ------------------------------------------------------------------ */
/*  Recipes card                                                       */
/* ------------------------------------------------------------------ */

const RECIPES_DEFAULTS = {
  list_id: "",
  language: "auto",
  heading: "",
  heading_icon: "mdi:chef-hat",
  columns: 2,
  default_icon: "mdi:silverware-fork-knife",
  default_color: "primary",
  empty_text: "",
  skip_duplicates: true,
  allow_edit: true,
};

class IntelligentShoppingListRecipesCard extends IslBaseCard {
  static getConfigElement() { return createEditor(EDITOR_RECIPES); }
  static getStubConfig(hass) { return stubConfig(hass); }

  constructor() {
    super();
    this._editing = false;
    this._form = null;
  }

  _normalizeConfig(config) {
    const merged = { ...RECIPES_DEFAULTS, ...config };
    merged.columns = Number(merged.columns) || 2;
    merged.skip_duplicates = merged.skip_duplicates !== false;
    return merged;
  }

  getCardSize() {
    return 2 + Math.ceil(this._snap.recipes.length / (this._config?.columns || 2));
  }

  _textDefaults() { return { heading: "rc_heading", empty_text: "rc_empty_text" }; }

  _onSnapshot() {
    this._renderBoard();
  }

  _applyRecipe(recipe) {
    const ingredients = (recipe?.ingredients || [])
      .map((s) => String(s || "").trim())
      .filter(Boolean);
    if (!ingredients.length) return;
    const payload = {
      summaries: ingredients,
      skip_duplicates: this._config.skip_duplicates !== false,
    };
    // `label` names the recipe in the list card's undo history. A backend
    // older than 3.6.0 rejects the unknown key, so retry without it.
    this._send("add_many", { ...payload, label: recipe.name || "" })
      .catch((e) => {
        const code = e?.code || e?.error?.code;
        if (code === "invalid_format") return this._send("add_many", payload);
        throw e;
      })
      .catch((e) => console.error("isl add_many failed", e));
  }

  /* ----- Recipe CRUD ----- */

  async _saveNew(form) {
    if (!form.name) return;
    await this._send("recipe/create", form);
    this._form = null;
    this._renderBoard();
  }

  async _saveEdit(uid, form) {
    if (!form.name) return;
    await this._send("recipe/update", { uid, ...form });
    this._form = null;
    this._renderBoard();
  }

  async _deleteRecipe(uid) {
    await this._send("recipe/remove", { uid });
    this._form = null;
    this._renderBoard();
  }

  /* ----- Render ----- */

  _render() {
    const cfg = this._config;
    this._renderedLang = this._lang();
    this.innerHTML = `
      <ha-card>
        <style>${TILE_BOARD_STYLES}</style>
        <div class="isl-card-root">
          <div class="isl-board-head">
            <ha-icon icon="${escapeAttr(cfg.heading_icon)}"></ha-icon>
            <span>${escapeHtml(this._txt("heading"))}</span>
            <span class="spacer"></span>
            ${cfg.allow_edit ? `
              <button class="isl-icon-btn" data-isl-action="toggle-edit" title="${escapeAttr(this._t("edit"))}">
                <ha-icon icon="mdi:pencil"></ha-icon>
              </button>` : ""}
          </div>
          <div data-isl="board"></div>
        </div>
      </ha-card>
    `;
    this._wireToolbar();
    this._rendered = true;
    this._renderBoard();
  }

  _wireToolbar() {
    const btn = this.querySelector('[data-isl-action="toggle-edit"]');
    if (btn) {
      btn.addEventListener("click", () => {
        this._editing = !this._editing;
        this._form = null;
        btn.classList.toggle("active", this._editing);
        this._renderBoard();
      });
    }
  }

  _renderBoard() {
    if (!this._rendered) return;
    const board = this.querySelector('[data-isl="board"]');
    if (!board) return;
    const cfg = this._config;
    const recipes = this._snap.recipes;

    if (this._form) {
      board.innerHTML = this._renderFormHtml();
      this._wireForm(board);
      return;
    }

    if (!recipes.length && !this._editing) {
      board.innerHTML = `<div class="isl-empty">${escapeHtml(this._txt("empty_text"))}</div>`;
      return;
    }

    const tileHtml = recipes.map((r) => {
      const color = r.color || cfg.default_color;
      const icon = r.icon || cfg.default_icon;
      const count = (r.ingredients || []).length;
      return `
        <div class="isl-tile" role="button" tabindex="0" data-uid="${escapeAttr(r.uid)}"
          style="--isl-tile-color: var(--${color}-color, var(--primary-color))"
          title="${escapeAttr((r.ingredients || []).join(", "))}">
          <ha-icon icon="${escapeAttr(icon)}"></ha-icon>
          <span class="isl-tile-name">${escapeHtml(r.name)}</span>
          <span class="isl-tile-sub">${escapeHtml(this._t("recipe_count", { n: count }))}</span>
          ${this._editing ? `
            <span class="isl-tile-actions">
              <button class="edit" data-isl-action="edit" data-uid="${escapeAttr(r.uid)}" title="${escapeAttr(this._t("edit"))}">
                <ha-icon icon="mdi:pencil"></ha-icon>
              </button>
              <button class="delete" data-isl-action="delete" data-uid="${escapeAttr(r.uid)}" title="${escapeAttr(this._t("delete"))}">
                <ha-icon icon="mdi:close"></ha-icon>
              </button>
            </span>` : ""}
        </div>
      `;
    }).join("");

    const addTile = this._editing ? `
      <div class="isl-tile isl-add-tile" role="button" tabindex="0" data-isl-action="new">
        <ha-icon icon="mdi:plus"></ha-icon>
        <span class="isl-tile-name">${escapeHtml(this._t("new_recipe"))}</span>
      </div>` : "";

    board.innerHTML = `
      <div class="isl-grid" style="grid-template-columns: repeat(${cfg.columns}, minmax(0, 1fr))">
        ${tileHtml}${addTile}
      </div>
    `;

    board.querySelectorAll(".isl-tile").forEach((tile) => {
      const uid = tile.getAttribute("data-uid");
      tile.addEventListener("click", (e) => {
        const actionEl = e.target.closest("[data-isl-action]");
        const action = actionEl?.getAttribute("data-isl-action");
        if (action === "edit") {
          e.stopPropagation();
          this._form = uid;
          this._renderBoard();
        } else if (action === "delete") {
          e.stopPropagation();
          this._deleteRecipe(uid);
        } else if (action === "new") {
          e.stopPropagation();
          this._form = "new";
          this._renderBoard();
        } else if (!this._editing) {
          const recipe = this._snap.recipes.find((r) => r.uid === uid);
          if (recipe) this._applyRecipe(recipe);
        }
      });
    });
  }

  _renderFormHtml() {
    const cfg = this._config;
    const isNew = this._form === "new";
    const recipe = isNew
      ? { name: "", icon: "", color: "", ingredients: [] }
      : (this._snap.recipes.find((r) => r.uid === this._form) || { name: "", icon: "", color: "", ingredients: [] });
    const ingredientsText = (recipe.ingredients || []).join("\n");
    return `
      <div class="isl-form">
        <div class="isl-form-row">
          <label>
            <span>${escapeHtml(this._t("name_required"))}</span>
            <input type="text" data-form="name" value="${escapeAttr(recipe.name)}" placeholder="${escapeAttr(this._t("rc_name_ph"))}" />
          </label>
        </div>
        <div class="isl-form-row">
          <label>
            <span>${escapeHtml(this._t("icon"))}</span>
            <ha-icon-picker data-form="icon"></ha-icon-picker>
          </label>
          <label>
            <span>${escapeHtml(this._t("color"))}</span>
            <select data-form="color">
              <option value="">(${escapeHtml(colorName(this._lang(), cfg.default_color))})</option>
              ${COLOR_CHOICES.map(
                (c) => `<option value="${c}" ${c === (recipe.color || "") ? "selected" : ""}>${escapeHtml(colorName(this._lang(), c))}</option>`
              ).join("")}
            </select>
          </label>
        </div>
        <label>
          <span>${escapeHtml(this._t("ingredients_label"))}</span>
          <textarea data-form="ingredients" rows="${Math.max(4, ingredientsText.split("\n").length)}"
            placeholder="${escapeAttr(this._t("ingredients_ph")).replace(/\n/g, "&#10;")}">${escapeText(ingredientsText)}</textarea>
        </label>
        <div class="isl-form-actions">
          ${!isNew ? `<button class="isl-btn danger" data-form-action="delete">${escapeHtml(this._t("delete"))}</button>` : ""}
          <span class="spacer"></span>
          <button class="isl-btn" data-form-action="cancel">${escapeHtml(this._t("cancel"))}</button>
          <button class="isl-btn primary" data-form-action="save">${escapeHtml(this._t(isNew ? "create" : "save"))}</button>
        </div>
      </div>
    `;
  }

  _wireForm(root) {
    const cfg = this._config;
    const isNew = this._form === "new";
    const recipe = isNew
      ? { icon: "", color: "" }
      : (this._snap.recipes.find((r) => r.uid === this._form) || {});
    const iconPicker = root.querySelector('ha-icon-picker[data-form="icon"]');
    if (iconPicker) {
      iconPicker.value = recipe.icon || "";
      iconPicker.placeholder = cfg.default_icon;
    }
    const get = (key) => {
      const el = root.querySelector(`[data-form="${key}"]`);
      const v = el?.value;
      return typeof v === "string" ? v : "";
    };
    const collect = () => ({
      name: get("name").trim(),
      icon: get("icon").trim(),
      color: get("color").trim(),
      ingredients: get("ingredients")
        .split("\n").map((s) => s.trim()).filter(Boolean),
    });
    root.querySelector('[data-form-action="save"]').addEventListener("click", () => {
      const form = collect();
      if (this._form === "new") this._saveNew(form);
      else this._saveEdit(this._form, form);
    });
    root.querySelector('[data-form-action="cancel"]').addEventListener("click", () => {
      this._form = null;
      this._renderBoard();
    });
    const del = root.querySelector('[data-form-action="delete"]');
    if (del) {
      del.addEventListener("click", () => {
        if (this._form && this._form !== "new") this._deleteRecipe(this._form);
      });
    }
    root.querySelector('[data-form="name"]').focus();
  }
}

/* ------------------------------------------------------------------ */
/*  Editors                                                            */
/*                                                                     */
/*  Built on HA's own <ha-form>. A field's label is `ed_<option>`.     */
/*  Text and icon options show their default as placeholder; leaving   */
/*  one empty keeps that default.                                      */
/*                                                                     */
/*  Layout: the list, then what it shows, then texts and icons folded  */
/*  away. Everything about AI sort sits in one box of its own.         */
/* ------------------------------------------------------------------ */

const INTEGRATION_PATH = `/config/integrations/integration/${WS_DOMAIN}`;

const EDITOR_STYLES = `
  .isl-ed { display: flex; flex-direction: column; gap: 24px; }
  .isl-ed-hint { font-size: 0.85rem; color: var(--secondary-text-color); line-height: 1.4; }
  .isl-ed-warn { color: var(--warning-color); }
  .isl-ed-ai {
    display: flex; flex-direction: column; gap: 16px; padding: 16px;
    border: 1px solid var(--divider-color); border-radius: 12px;
  }
  .isl-ed-ai-head { display: flex; align-items: center; gap: 8px; font-weight: 600; }
  .isl-ed-ai-head ha-icon { color: var(--primary-color); }
  .isl-ed-ai a { color: var(--primary-color); }
  .isl-ed [hidden] { display: none; }
`;

class IslBaseEditor extends HTMLElement {
  constructor() {
    super();
    this._config = null;
    this._hass = null;
    this._lists = null; // null = not loaded yet
  }

  setConfig(config) {
    this._config = { ...this._defaults(), ...config };
    this._update();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._load();
    this._update();
  }

  async _load() {
    try {
      this._lists = await fetchLists(this._hass);
    } catch (e) {
      console.warn("isl editor: could not load the lists", e);
    }
    this._update();
  }

  /* ----- per card type ----- */

  _defaults() { return {}; }
  _cardType() { return TYPE_LIST; }
  /** Config text keys → I18N keys of their defaults (same as the card). */
  _textDefaults() { return {}; }
  _schema() { return []; }

  /* ----- texts ----- */

  /** The editor is a settings screen: it follows the viewer, like HA's own. */
  _lang() { return hassLang(this._hass); }

  /** The language the card itself will use, for the default texts shown. */
  _cardLang() {
    const list = this._lists?.find((l) => l.list_id === this._config?.list_id);
    const listLang = list && !("language" in list) ? LEGACY_LIST_LANGUAGE : list?.language;
    return pickLang(this._config?.language, listLang) || hassLang(this._hass);
  }

  _t(key, vars) { return tr(this._lang(), key, vars); }

  /* ----- schema helpers ----- */

  _fText(name) {
    const def = this._textDefaults()[name];
    return { name, ...(def ? { default: tr(this._cardLang(), def) } : {}), selector: { text: {} } };
  }

  _fIcon(name) {
    return { name, selector: { icon: { placeholder: this._defaults()[name] } } };
  }

  _fBool(name) { return { name, selector: { boolean: {} } }; }

  /** `options`: [{value, label}] (labels already translated). */
  _fSelect(name, options) {
    return { name, required: true, selector: { select: { mode: "dropdown", options } } };
  }

  _fColor(name) {
    return this._fSelect(name, COLOR_CHOICES.map((c) => ({ value: c, label: colorName(this._lang(), c) })));
  }

  _fLanguage() {
    return this._fSelect("language",
      LANGUAGES.map((l) => ({ value: l, label: this._t(`lang_${l}`) })));
  }

  _fList() {
    const cur = this._config.list_id;
    const options = (this._lists || []).map((l) => ({ value: l.list_id, label: l.name }));
    if (cur && !options.some((o) => o.value === cur)) {
      options.push({
        value: cur, label: this._lists ? `${cur} (${this._t("ed_unknown")})` : cur,
      });
    }
    return { ...this._fSelect("list_id", options), label: "ed_list" };
  }

  _grid(...schema) { return { name: "", type: "grid", schema }; }

  _group(titleKey, icon, schema, expanded = false) {
    return {
      name: titleKey, type: "expandable", flatten: true,
      title: this._t(titleKey), icon, expanded, schema,
    };
  }

  /* ----- config plumbing ----- */

  /** Only what differs from the defaults is written to the dashboard. */
  _minimize(cfg) {
    const out = { type: `custom:${this._cardType()}` };
    const defaults = this._defaults();
    for (const [k, v] of Object.entries(cfg)) {
      if (k === "type") continue;
      if (defaults[k] !== undefined && v === defaults[k]) continue;
      if (v === "" || v === null || v === undefined) continue;
      out[k] = v;
    }
    return out;
  }

  _changed(ev) {
    ev.stopPropagation();
    // A cleared field comes back as undefined or "": both mean the default.
    const next = { ...this._defaults() };
    for (const [k, v] of Object.entries({ ...this._config, ...ev.detail.value })) {
      if (v !== undefined && v !== null && v !== "") next[k] = v;
    }
    this._config = next;
    this._update();
    this.dispatchEvent(new CustomEvent("config-changed", {
      detail: { config: this._minimize(next) },
      bubbles: true, composed: true,
    }));
  }

  /* ----- rendering: built once, then only fed new data ----- */

  _createForm() {
    const form = document.createElement("ha-form");
    form.computeLabel = (field) => this._t(field.label || `ed_${field.name}`);
    form.computeHelper = (field) => (field.help ? this._t(field.help) : undefined);
    form.addEventListener("value-changed", (ev) => this._changed(ev));
    return form;
  }

  _build() {
    this.innerHTML = `
      <style>${EDITOR_STYLES}</style>
      <div class="isl-ed"><div class="isl-ed-hint isl-ed-warn" data-ed="no-lists" hidden></div></div>`;
    this._form = this._createForm();
    this.querySelector(".isl-ed").append(this._form);
  }

  _feed(form, schema) {
    form.hass = this._hass;
    // A new schema object re-renders the form, so only pass real changes. The
    // labels aren't in the schema, but follow the language.
    const key = this._lang() + JSON.stringify(schema);
    if (form._islSchema !== key) {
      form._islSchema = key;
      form.schema = schema;
    }
    // Icons left at their default are shown as the field's placeholder.
    const defaults = this._defaults();
    form.data = Object.fromEntries(Object.entries(this._config).filter(
      ([k, v]) => !(k.endsWith("icon") && v === defaults[k])));
  }

  _update() {
    if (!this._config || !this._hass) return;
    if (!this._form) this._build();
    const none = this.querySelector('[data-ed="no-lists"]');
    none.hidden = !(this._lists && !this._lists.length);
    none.textContent = this._t("ed_no_lists");
    this._feed(this._form, this._schema());
  }
}

/* --- list editor --- */

class IntelligentShoppingListEditor extends IslBaseEditor {
  constructor() {
    super();
    this._ai = null;      // {configured, model, keys, groups} from the backend
    this._aiError = null; // error code if it could not be loaded
  }

  _defaults() { return LIST_DEFAULTS; }
  _cardType() { return TYPE_LIST; }
  _textDefaults() { return IntelligentShoppingListCard.prototype._textDefaults(); }

  async _load() {
    const ai = this._hass.connection
      .sendMessagePromise({ type: `${WS_DOMAIN}/ai/config` })
      .then((res) => { this._ai = res; })
      .catch((e) => {
        this._aiError = e?.code || e?.error?.code || "error";
        console.warn("isl editor: could not load AI settings", e);
      });
    await Promise.all([super._load(), ai]);
    this._update();
  }

  _schema() {
    return [
      this._fList(),
      this._fText("title"),
      this._group("ed_sec_display", "mdi:eye-outline", [
        this._fSelect("display_order",
          DISPLAY_ORDERS.map((o) => ({ value: o, label: this._t(`order_${o}`) }))),
        this._fBool("hide_completed"),
        this._fBool("show_count"),
        this._fBool("show_undo"),
        this._fBool("clear_completed"),
      ], true),
      this._group("ed_sec_texts", "mdi:format-text", [
        { ...this._fLanguage(), help: "ed_texts_help" },
        this._grid(
          this._fText("list_heading"), this._fText("count_template"),
          this._fText("add_placeholder"), this._fText("empty_list_text"),
          this._fText("add_button_label"), this._fText("remove_label"),
          this._fText("clear_completed_label")),
      ]),
      this._group("ed_sec_icons", "mdi:palette-outline", [
        this._grid(
          this._fIcon("list_heading_icon"), this._fIcon("add_button_icon"),
          this._fIcon("remove_icon"), this._fIcon("undo_icon"),
          this._fIcon("clear_completed_icon"), this._fColor("clear_completed_color")),
      ]),
    ];
  }

  _aiSchema() {
    if (!this._config.ai_sort) return [this._fBool("ai_sort")];
    const cur = this._config.ai_sort_key;
    const options = (this._ai?.keys || []).map((k) => ({ value: k, label: k }));
    if (cur && !options.some((o) => o.value === cur)) {
      options.push({ value: cur, label: this._ai ? `${cur} (${this._t("ed_unknown")})` : cur });
    }
    return [
      this._fBool("ai_sort"),
      this._fSelect("ai_sort_key", options),
      this._grid(this._fText("ai_sort_label"), this._fIcon("ai_sort_icon")),
    ];
  }

  /** [text, is it a problem?] */
  _aiHint() {
    if (this._aiError) {
      const old = this._aiError === "unknown_command";
      return [this._t(old ? "ed_ai_hint_restart" : "ed_ai_hint_error"), true];
    }
    if (!this._ai || !this._config.ai_sort) return ["", false];
    if (!this._ai.configured) return [this._t("ed_ai_hint_not_configured"), true];
    if (!this._ai.keys?.length) return [this._t("ed_ai_hint_no_keys"), true];
    const order = this._config.display_order;
    if (order !== "manual" && order !== "none") return [this._t("ed_ai_hint_order"), true];
    const groups = this._ai.groups?.[this._config.ai_sort_key];
    return [groups ? this._t("ed_ai_hint_groups", { groups: groups.join(", ") }) : "", false];
  }

  _build() {
    super._build();
    const box = document.createElement("div");
    box.className = "isl-ed-ai";
    box.innerHTML = `
      <div class="isl-ed-ai-head"><ha-icon icon="mdi:creation"></ha-icon><span data-ed="ai-title"></span></div>
      <div class="isl-ed-hint"><span data-ed="ai-about"></span>
        <a href="${INTEGRATION_PATH}" target="_blank" rel="noreferrer" data-ed="ai-link"></a></div>
      <div class="isl-ed-hint" data-ed="ai-hint"></div>`;
    this._aiForm = this._createForm();
    box.querySelector('[data-ed="ai-hint"]').before(this._aiForm);
    this.querySelector(".isl-ed").append(box);
  }

  _update() {
    super._update();
    if (!this._aiForm) return;
    const set = (name, text) => {
      const el = this.querySelector(`[data-ed="${name}"]`);
      el.textContent = text;
      return el;
    };
    set("ai-title", this._t("ed_ai_section"));
    set("ai-about", this._t("ed_ai_about"));
    set("ai-link", this._t("ed_ai_open"));
    const [text, problem] = this._aiHint();
    const hint = set("ai-hint", text);
    hint.hidden = !text;
    hint.classList.toggle("isl-ed-warn", problem);
    this._feed(this._aiForm, this._aiSchema());
  }
}

/* --- tile-board editors (quick-add + recipes share one layout) --- */

class IslTileBoardEditor extends IslBaseEditor {
  _extraToggles() { return []; }

  _schema() {
    return [
      this._fList(),
      this._group("ed_sec_display", "mdi:eye-outline", [
        { name: "columns", selector: { number: { min: 1, max: 6, mode: "slider" } } },
        this._fBool("allow_edit"),
        ...this._extraToggles(),
      ], true),
      this._group("ed_sec_texts", "mdi:format-text", [
        { ...this._fLanguage(), help: "ed_texts_help" },
        this._fText("heading"),
        this._fText("empty_text"),
      ]),
      this._group("ed_sec_icons", "mdi:palette-outline", [
        this._grid(
          this._fIcon("heading_icon"), this._fIcon("default_icon"),
          this._fColor("default_color")),
      ]),
    ];
  }
}

class IntelligentShoppingListQuickAddEditor extends IslTileBoardEditor {
  _defaults() { return QUICK_ADD_DEFAULTS; }
  _cardType() { return TYPE_QUICK_ADD; }
  _textDefaults() { return IntelligentShoppingListQuickAddCard.prototype._textDefaults(); }
}

class IntelligentShoppingListRecipesEditor extends IslTileBoardEditor {
  _defaults() { return RECIPES_DEFAULTS; }
  _cardType() { return TYPE_RECIPES; }
  _textDefaults() { return IntelligentShoppingListRecipesCard.prototype._textDefaults(); }
  _extraToggles() { return [this._fBool("skip_duplicates")]; }
}

/* ------------------------------------------------------------------ */
/*  Registration                                                       */
/* ------------------------------------------------------------------ */

const defs = [
  [TYPE_LIST, IntelligentShoppingListCard],
  [TYPE_QUICK_ADD, IntelligentShoppingListQuickAddCard],
  [TYPE_RECIPES, IntelligentShoppingListRecipesCard],
  [EDITOR_LIST, IntelligentShoppingListEditor],
  [EDITOR_QUICK_ADD, IntelligentShoppingListQuickAddEditor],
  [EDITOR_RECIPES, IntelligentShoppingListRecipesEditor],
];
for (const [name, cls] of defs) {
  if (!customElements.get(name)) customElements.define(name, cls);
}

window.customCards = window.customCards || [];
const cards = [
  {
    type: TYPE_LIST,
    text: "picker_list",
  },
  {
    type: TYPE_QUICK_ADD,
    text: "picker_quick_add",
  },
  {
    type: TYPE_RECIPES,
    text: "picker_recipes",
  },
];
for (const { type, text } of cards) {
  if (!window.customCards.some((x) => x.type === type)) {
    window.customCards.push({
      type,
      preview: false,
      // Read when the card picker opens: the language isn't known yet here.
      get name() { return tr(hassLang(), `${text}_name`); },
      get description() { return tr(hassLang(), `${text}_desc`); },
    });
  }
}
