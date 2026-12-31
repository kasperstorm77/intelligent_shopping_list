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

const CARD_VERSION = "3.11.1";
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

/**
 * The themes of the Family Sharing app, for a card's `theme`. The same words
 * and colours as there; "home_assistant" keeps those of the dashboard's theme.
 * Each has light and dark: `THEME_ROLES`' colours, in that order.
 */
const THEME_ROLES = {
  // --ha-color-form-…: Home Assistant's icon picker in the form
  card: ["--card-background-color", "--ha-card-background", "--ha-color-form-background"],
  raised: ["--isl-raised", "--ha-color-form-background-hover"], // the menu
  field: ["--secondary-background-color"],
  line: ["--divider-color", "--ha-card-border-color"],
  text: ["--primary-text-color"],
  text2: ["--secondary-text-color"],
  tint: ["--primary-color"], // words and signs to press, focus
  fill: ["--isl-fill"], // the plus and "Save", with `onfill` on it
  onfill: ["--isl-on-fill"],
  green: ["--success-color"],
  red: ["--error-color"],
};
const LIGHT_GROUND = "#FFFFFF #FFFFFF #F1F1F1 #DBDBDB #111114";
const THEMES = {
  clear: {
    light: `${LIGHT_GROUND} #68686C #1B62D9 #1E6EF4 #FFFFFF #007A2C #CF1328`,
    dark: "#1C1C1E #2C2C2E #333334 #3C3C3E #FFFFFF #AEAEB2 #5CB8FF #0077D1 #FFFFFF #4AD968 #FF666A",
  },
  sky: {
    light: `${LIGHT_GROUND} #616165 #006990 #007EAE #FFFFFF #007029 #C11125`,
    dark: "#16374F #1E425C #2D4B61 #375368 #FFFFFF #C4C4C7 #6DD9FF #3CD3FE #111114 #5CDD77 #FFB0B2",
  },
  lagoon: {
    light: `${LIGHT_GROUND} #646468 #006F83 #008198 #FFFFFF #00762B #C81227`,
    dark: "#1B2528 #2A3437 #323B3E #3B4446 #FFFFFF #AEAEB2 #3BDDEC #00D2E0 #111114 #4AD968 #FF8D90",
  },
  meadow: {
    light: `${LIGHT_GROUND} #666669 #00772C #008832 #FFFFFF #00772C #CB1227`,
    dark: "#1D2521 #2C3430 #343B37 #3D4440 #FFFFFF #AEAEB2 #4AD968 #30D158 #111114 #4AD968 #FF888C",
  },
  honey: {
    light: `${LIGHT_GROUND} #68686C #8F5E00 #FFCC00 #111114 #007A2C #CF1328`,
    dark: "#27251C #37342C #3D3B33 #45443C #FFFFFF #B7B7BA #FEDF43 #FFD600 #111114 #4AD968 #FF9DA0",
  },
  apricot: {
    light: `${LIGHT_GROUND} #646468 #AB4800 #C55300 #FFFFFF #00762B #CB1227`,
    dark: "#27221F #37312E #3D3835 #45413E #FFFFFF #AEAEB2 #FFA056 #FF9230 #111114 #4AD968 #FF8487",
  },
  berry: {
    light: `${LIGHT_GROUND} #5F5F63 #BD0F3F #E7124D #FFFFFF #006F28 #BD1124`,
    dark: "#271D21 #372D30 #3D3437 #453D40 #FFFFFF #AEAEB2 #FF8AC4 #DB2F52 #FFFFFF #4AD968 #FF676B",
  },
  plum: {
    light: `${LIGHT_GROUND} #5F5F63 #9B29AB #B02FC2 #FFFFFF #006F28 #BF1125`,
    dark: "#261D29 #352C38 #3C343E #443D47 #FFFFFF #AEAEB2 #EA8DFF #BF2DD3 #FFFFFF #4AD968 #FF696D",
  },
};
const DEFAULT_THEME = "clear";
const THEME_CHOICES = [...Object.keys(THEMES), "home_assistant"];

/** Give a card its theme's colours; rows, form and menu inherit them. */
const applyTheme = (el, theme, dark) => {
  const mode = dark ? "dark" : "light";
  const name = THEME_CHOICES.includes(theme) ? theme : DEFAULT_THEME;
  if (el._islTheme === `${name} ${mode}`) return;
  el._islTheme = `${name} ${mode}`;
  const colors = THEMES[name]?.[mode].split(" ");
  Object.values(THEME_ROLES).forEach((variables, i) => variables.forEach((variable) => {
    if (colors) el.style.setProperty(variable, colors[i]);
    else el.style.removeProperty(variable);
  }));
  el.style.colorScheme = colors ? mode : ""; // the browser's own list of a select
};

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
    count_template: "{count} varer",
    list_name: "Indkøbsliste",
    add_placeholder: "Tilføj, fx 2 l mælk",
    add_button_label: "Tilføj",
    remove_label: "Fjern",
    empty_list_text: "Listen er tom.",
    clear_completed_label: "Ryd",
    basket: "I kurven",
    show_more: "Vis {n} flere",
    show_fewer: "Vis færre",
    ai_sort_label: "Sortér med AI",
    // text options' defaults — quick-add / recipes
    qa_heading: "Faste varer",
    qa_empty_text: "Ingen faste varer endnu. Tryk på blyanten for at tilføje.",
    rc_heading: "Opskrifter",
    rc_empty_text: "Ingen opskrifter endnu. Tryk på blyanten for at oprette en.",
    // list card
    drag_title: "Træk for at flytte",
    drag_aria: "Træk for at flytte, eller brug piletasterne",
    more: "Flere valg",
    edit_item: "Ret vare",
    edit_recipe: "Rediger opskrift",
    delete_recipe: "Slet",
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
    undo: "Fortryd",
    removed_quick_add: "{name} er fjernet.",
    removed_recipe: "{name} er slettet.",
    needs_restart_undo: "Fortryd kræver den nye version af integrationen — genstart Home Assistant.",
    u_complete: "afkrydsning af {name}",
    u_uncomplete: "fjernet afkrydsning af {name}",
    u_rename: "omdøbning af {name} til {new_name}",
    u_edit: "ændring af {name}",
    u_quick_add: "tilføjelse af {name}",
    u_quick_add_increment: "tilføjelse af {name} ({new_name_raw})",
    u_recipe: "opskriften {label} ({items})",
    u_add_many: "{items} tilføjet",
    u_remove: "fjernelse af {name}",
    u_remove_quick_add: "fjernelse af {name} fra faste varer",
    u_remove_recipe: "sletning af {name}",
    items_one: "{n} vare",
    items_other: "{n} varer",
    // tile boards
    edit: "Rediger",
    done: "Færdig",
    cancel: "Fortryd",
    add: "Tilføj",
    save: "Gem",
    create: "Opret",
    name_required: "Navn *",
    icon: "Ikon",
    color: "Farve",
    qa_name_ph: "Fx 1 l mælk",
    rc_name_ph: "Fx Pasta Carbonara",
    new_recipe: "Ny opskrift",
    ingredients_label: "Ingredienser",
    ingredients_ph: "Tilføj en ingrediens, fx 5 dl mælk",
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
    ed_theme: "Tema",
    ed_sec_texts: "Tekster og sprog",
    ed_sec_icons: "Ikoner og farver",
    ed_texts_help: "Tomme felter bruger standardteksten.",
    ed_display_order: "Sortering",
    order_manual: "Manuel (træk for at flytte)",
    order_alpha_asc: "A → Å",
    order_alpha_desc: "Å → A",
    order_none: "Som modtaget",
    ed_show_count: "Vis antal varer",
    ed_show_undo: "Vis fortryd-knap",
    ed_clear_completed: "Vis \"Ryd\" ved kurven",
    ed_count_template: "Antal varer ({count} = antal)",
    ed_add_placeholder: "Tekst i tilføj-feltet",
    ed_add_button_label: "Tilføj-knap (værktøjstip)",
    ed_remove_label: "Fjern (i menuen)",
    ed_empty_list_text: "Når listen er tom",
    ed_clear_completed_label: "Ryd kurven",
    ed_list_heading_icon: "Ved listens navn",
    ed_add_button_icon: "Tilføj",
    ed_undo_icon: "Fortryd",
    ed_shop_about: "Butikkens kategorier og AI-sortering vælges i integrationen under OpenRouter AI, én gang for alle dashboards.",
    ed_shop_open: "Åbn integrationen",
    ed_ai_sort_label: "AI-sortering (værktøjstip)",
    ed_ai_sort_icon: "AI-sortering",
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
    picker_quick_add_name: "Intelligent Shopping List – faste varer",
    picker_quick_add_desc: "Felter, der tilføjer en vare til listen med ét tryk.",
    picker_recipes_name: "Intelligent Shopping List – opskrifter",
    picker_recipes_desc: "Felter, der tilføjer alle ingredienser i en opskrift på én gang.",
    // themes, as in the Family Sharing app
    theme_clear: "Klar",
    theme_sky: "Himmel",
    theme_lagoon: "Lagune",
    theme_meadow: "Eng",
    theme_honey: "Honning",
    theme_apricot: "Abrikos",
    theme_berry: "Bær",
    theme_plum: "Blomme",
    theme_home_assistant: "Som Home Assistant",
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
    count_template: "{count} items",
    list_name: "Shopping list",
    add_placeholder: "Add, e.g. 2 l milk",
    add_button_label: "Add",
    remove_label: "Remove",
    empty_list_text: "The list is empty.",
    clear_completed_label: "Clear",
    basket: "In the basket",
    show_more: "Show {n} more",
    show_fewer: "Show fewer",
    ai_sort_label: "Sort with AI",
    qa_heading: "Usual items",
    qa_empty_text: "No usual items yet. Tap the pencil to add some.",
    rc_heading: "Recipes",
    rc_empty_text: "No recipes yet. Tap the pencil to create one.",
    drag_title: "Drag to move",
    drag_aria: "Drag to move, or use the arrow keys",
    more: "More options",
    edit_item: "Edit item",
    edit_recipe: "Edit recipe",
    delete_recipe: "Delete",
    err_backend_missing: "Intelligent Shopping List backend not found. Restart Home Assistant to load the new version of the integration.",
    err_list_missing: "The list '{list}' does not exist. Add it under Settings → Devices & services.",
    err_list_load: "Could not load the list '{list}': {msg}.",
    err_no_list: "No list is selected. Choose one in the card's settings (list_id).",
    err_unauthorized: "access denied",
    err_timeout: "Home Assistant did not answer in time",
    err_connection_lost: "the connection to Home Assistant was lost",
    needs_restart_move: "Moving items needs the new version of the integration — restart Home Assistant.",
    unknown_error: "unknown error",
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
    undo: "Undo",
    removed_quick_add: "{name} is removed.",
    removed_recipe: "{name} is deleted.",
    needs_restart_undo: "Undo needs the new version of the integration — restart Home Assistant.",
    u_complete: "checking off {name}",
    u_uncomplete: "unchecking {name}",
    u_rename: "renaming {name} to {new_name}",
    u_edit: "change of {name}",
    u_quick_add: "adding {name}",
    u_quick_add_increment: "adding {name} ({new_name_raw})",
    u_recipe: "the recipe {label} ({items})",
    u_add_many: "{items} added",
    u_remove: "removing {name}",
    u_remove_quick_add: "removing {name} from the usual items",
    u_remove_recipe: "deleting {name}",
    items_one: "{n} item",
    items_other: "{n} items",
    edit: "Edit",
    done: "Done",
    cancel: "Cancel",
    add: "Add",
    save: "Save",
    create: "Create",
    name_required: "Name *",
    icon: "Icon",
    color: "Colour",
    qa_name_ph: "E.g. 1 l milk",
    rc_name_ph: "E.g. Pasta carbonara",
    new_recipe: "New recipe",
    ingredients_label: "Ingredients",
    ingredients_ph: "Add an ingredient, e.g. 5 dl milk",
    ed_list: "List",
    ed_unknown: "unknown",
    ed_no_lists: "There are no lists yet. Create one under Settings → Devices & services → Add integration → Intelligent Shopping List.",
    ed_title: "Title",
    ed_language: "Language",
    lang_auto: "Automatic (the list's language, else Home Assistant's)",
    lang_da: "Dansk",
    lang_en: "English",
    ed_sec_display: "Display",
    ed_theme: "Theme",
    ed_sec_texts: "Texts and language",
    ed_sec_icons: "Icons and colours",
    ed_texts_help: "Empty fields use the default text.",
    ed_display_order: "Sort order",
    order_manual: "Manual (drag to move)",
    order_alpha_asc: "A → Z",
    order_alpha_desc: "Z → A",
    order_none: "As received",
    ed_show_count: "Show the number of items",
    ed_show_undo: "Show undo button",
    ed_clear_completed: "Show \"Clear\" at the basket",
    ed_count_template: "Number of items ({count} = number)",
    ed_add_placeholder: "Text in the add field",
    ed_add_button_label: "Add button (tooltip)",
    ed_remove_label: "Remove (in the menu)",
    ed_empty_list_text: "When the list is empty",
    ed_clear_completed_label: "Clear the basket",
    ed_list_heading_icon: "By the list's name",
    ed_add_button_icon: "Add",
    ed_undo_icon: "Undo",
    ed_shop_about: "The shop's categories and AI sort are set up in the integration under OpenRouter AI, once for all dashboards.",
    ed_shop_open: "Open the integration",
    ed_ai_sort_label: "AI sort (tooltip)",
    ed_ai_sort_icon: "AI sort",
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
    picker_quick_add_name: "Intelligent Shopping List – usual items",
    picker_quick_add_desc: "Tiles that add an item to the list with one tap.",
    picker_recipes_name: "Intelligent Shopping List – recipes",
    picker_recipes_desc: "Tiles that add all the ingredients of a recipe at once.",
    // themes, as in the Family Sharing app
    theme_clear: "Clear",
    theme_sky: "Sky",
    theme_lagoon: "Lagoon",
    theme_meadow: "Meadow",
    theme_honey: "Honey",
    theme_apricot: "Apricot",
    theme_berry: "Berry",
    theme_plum: "Plum",
    theme_home_assistant: "As Home Assistant",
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
// Goes into the HTML as it is, so only a name from the list is used.
const tileColor = (...colors) =>
  colors.find((c) => COLOR_CHOICES.includes(c)) || "primary";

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

/* --- Amounts: 10 dl shows as 1 l, and items with one name are added up --- */
/* The backend (amounts.py) splits an item's text into name, amount,         */
/* amount_max, unit and note; the card only adds up and writes.              */

// `size` is in g or ml. Units without a `kind` are only counted.
const UNITS = {
  g: { kind: "mass", size: 1 },
  kg: { kind: "mass", size: 1000 },
  ml: { kind: "volume", size: 1 },
  cl: { kind: "volume", size: 10 },
  dl: { kind: "volume", size: 100, fractions: true },
  l: { kind: "volume", size: 1000 },
  tsp: { kind: "volume", size: 5, fractions: true, da: ["tsk"], en: ["tsp"] },
  tbsp: { kind: "volume", size: 15, fractions: true, da: ["spsk"], en: ["tbsp"] },
  clove: { da: ["fed"], en: ["clove", "cloves"] },
  can: { da: ["dåse", "dåser"], en: ["can", "cans"] },
  pack: { da: ["pakke", "pakker"], en: ["pack", "packs"] },
  jar: { da: ["glas"], en: ["jar", "jars"] },
  bottle: { da: ["flaske", "flasker"], en: ["bottle", "bottles"] },
  bag: { da: ["pose", "poser"], en: ["bag", "bags"] },
  tray: { da: ["bakke", "bakker"], en: ["tray", "trays"] },
  bunch: { da: ["bundt", "bundter"], en: ["bunch", "bunches"] },
  slice: { da: ["skive", "skiver"], en: ["slice", "slices"] },
  handful: { da: ["håndfuld", "håndfulde"], en: ["handful", "handfuls"] },
  sprig: { da: ["kvist", "kviste"], en: ["sprig", "sprigs"] },
  leaf: { da: ["blad", "blade"], en: ["leaf", "leaves"] },
  pinch: { da: ["knivspids", "knivspidser"], en: ["pinch", "pinches"] },
  drop: { da: ["dråbe", "dråber"], en: ["drop", "drops"] },
  stalk: { da: ["stilk", "stilke"], en: ["stalk", "stalks"] },
};
// Shown in the larger unit from 1000 g or ml on. Nothing is ever converted
// down, and 10 ml stays 10 ml.
const LARGER_UNIT = { g: "kg", ml: "l", cl: "l", dl: "l" };
const FRACTION_SIGNS = { "¼": 1 / 4, "⅓": 1 / 3, "½": 1 / 2, "⅔": 2 / 3, "¾": 3 / 4 };

const formatAmount = (lang, n, fractions = false) => {
  const sign = fractions && Object.keys(FRACTION_SIGNS).find(
    (key) => Math.abs((n % 1) - FRACTION_SIGNS[key]) < 0.005
  );
  if (sign) return `${Math.floor(n) || ""}${sign}`;
  const text = String(Number(n.toFixed(n >= 100 ? 0 : n >= 10 ? 1 : 2)));
  return lang === "da" ? text.replace(".", ",") : text;
};

/** The unit a sum is shown in; `max` is in g or ml. */
const sumUnit = (kind, units, max) => {
  const large = max >= 1000 - 1e-6;
  if (units.size === 1) {
    const [unit] = units;
    return large && LARGER_UNIT[unit] ? LARGER_UNIT[unit] : unit;
  }
  if (kind === "mass") return large ? "kg" : "g";
  return large ? "l" : max >= 100 ? "dl" : "ml";
};

/**
 * What a row of items amounts to: "2,4 l + 1×". Among several, an item
 * without an amount counts as one, like a quick-add tile; alone it has none.
 */
const amountText = (lang, items) => {
  if (items.length === 1 && items[0].amount === undefined) return "";
  const sums = new Map();
  for (const { amount = 1, amount_max: max = amount, unit = "" } of items) {
    const { kind = unit, size = 1 } = UNITS[unit] || {};
    const sum = sums.get(kind) || { min: 0, max: 0, units: new Set() };
    sum.min += amount * size;
    sum.max += max * size;
    sum.units.add(unit);
    sums.set(kind, sum);
  }
  const write = ([kind, sum]) => {
    const unit = sumUnit(kind, sum.units, sum.max);
    const { size = 1, fractions = !unit } = UNITS[unit] || {};
    const [min, max] = [sum.min, sum.max].map((n) =>
      formatAmount(lang, n / size, fractions)
    );
    const number = min === max ? max : `${min}–${max}`;
    if (!unit) return /^\d+$/.test(max) ? `${number}×` : number;
    const names = UNITS[unit]?.[lang] || [unit];
    return `${number} ${sum.max / size > 1 ? names[names.length - 1] : names[0]}`;
  };
  // Pieces last: "2,4 l + 1×" reads better than "1× + 2,4 l".
  return [...sums].sort((a, b) => (a[0] === "") - (b[0] === "")).map(write).join(" + ");
};

// Without `name`: a backend older than 3.9.0, until Home Assistant restarts.
const itemName = (item) => item.name ?? item.summary ?? "";

const nameKey = (item) => itemName(item).toLowerCase().replace(/\s+/g, " ");

/**
 * What one of a thing is, from the quick-add tiles: with a tile "1 l milk",
 * one milk is a litre, also when someone just types "milk" or "2× milk".
 */
const tileUnits = (tiles) => new Map(
  tiles
    .filter(({ item }) => item?.unit && item.amount_max === undefined)
    .map(({ item }) => [nameKey(item), item])
);

/** One row for these items of the same name; `text` is it written out. */
const makeRow = (lang, items, units = new Map()) => {
  const amount = amountText(lang, items.map((item) => {
    const one = item.unit ? undefined : units.get(nameKey(item));
    if (!one) return item;
    const { amount: n = 1, amount_max: max = n } = item;
    return { amount: n * one.amount, amount_max: max * one.amount, unit: one.unit };
  }));
  const name = itemName(items[0]);
  const note = [...new Set(items.map((i) => i.note).filter(Boolean))].join(", ");
  const text = [amount, name, note && `(${note})`].filter(Boolean).join(" ");
  return {
    id: items[0].uid, items, name, amount, note, text,
    done: items[0].status === "completed",
  };
};

/**
 * The list's rows: open items with the same name (in any case) share one, at
 * the first one's place. Completed items only share one if they were checked
 * off together: the list remembers old ones, and those are separate shopping.
 */
const groupItems = (lang, items, units) => {
  const rows = [];
  const shared = new Map();
  for (const item of items) {
    const name = nameKey(item);
    const key = item.status === "completed" ? `${item.batch || item.uid}\n${name}` : name;
    const same = shared.get(key);
    if (same) { same.push(item); continue; }
    const row = [item];
    rows.push(row);
    shared.set(key, row);
  }
  return rows.map((own) => makeRow(lang, own, units));
};

/**
 * Checked-off rows, the latest first: one ticked by mistake must not be behind
 * "Show more". `rev` is the time of an item's last change (none before 3.9.0).
 */
const latestFirst = (rows) => {
  const rev = (row) => Math.max(...row.items.map((i) => i.rev || 0));
  return [...rows].sort((a, b) => rev(b) - rev(a));
};

const sortItems = (items, order) => {
  // "manual" and "none" both keep the persisted order; only "manual"
  // enables drag-to-reorder in the list card.
  if (order === "none" || order === "manual") return items;
  const dir = order === "alpha_desc" ? -1 : 1;
  return [...items].sort(
    (a, b) =>
      dir *
      itemName(a).localeCompare(itemName(b), undefined, {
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
    this._renderedSetup = null;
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
    this._applyTheme();
    this._render();
  }

  _applyTheme() {
    if (this._hass) applyTheme(this, this._config.theme, this._hass.themes?.darkMode);
  }

  _normalizeConfig(config) {
    return config;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    this._applyTheme();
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
            name: msg?.name || "",
            items: Array.isArray(msg?.items) ? msg.items : [],
            quick_add: Array.isArray(msg?.quick_add) ? msg.quick_add : [],
            recipes: Array.isArray(msg?.recipes) ? msg.recipes : [],
            // {shop, ai_sort} from the integration's settings;
            // null = the list was never set up there.
            shop_setup: msg?.shop_setup || null,
            // Set for the list in the integration (older backend: always shown).
            show_completed: msg?.show_completed ?? true,
            completed_limit: msg?.completed_limit ?? 5, // rows before "Show more"
            // null = backend older than 3.6.0 (no undo support).
            undo: msg?.undo && typeof msg.undo === "object" ? msg.undo : null,
            language: typeof msg?.language === "string"
              ? msg.language
              : (msg && !("language" in msg) ? LEGACY_LIST_LANGUAGE : null),
          };
          this._snapReceived = true;
          // The list's settings can change texts and buttons: rebuild then.
          if (this._rendered && this._setup() !== this._renderedSetup) this._render();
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

  /** What the card is built from besides its own config. */
  _setup() { return this._lang(); }

  /** Show a message at the bottom of the screen; `options` are Home Assistant's. */
  _notify(message, options = {}) {
    this.dispatchEvent(new CustomEvent("hass-notification", {
      detail: { message, ...options }, bubbles: true, composed: true,
    }));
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
/*  Shared parts: every place that shows or takes an item uses these   */
/* ------------------------------------------------------------------ */

/**
 * Amount and name as one text, with small print below: how an item looks,
 * wherever it stands.
 */
const itemHtml = ({ amount, name, note }) => `
  <span class="isl-text">
    <span class="isl-name">${escapeHtml(`${amount} ${name}`.trim())}</span>
    ${note ? `<span class="isl-note">${escapeHtml(note)}</span>` : ""}
  </span>`;

/** The field to add a line, with its button. */
const addLineHtml = ({ placeholder, label, icon }) => `
  <div class="isl-add-row">
    <input type="text" class="isl-input" data-isl="input" autocomplete="off"
      placeholder="${escapeAttr(placeholder)}" />
    <button type="button" class="isl-add-btn" data-isl="add" title="${escapeAttr(label)}">
      <ha-icon icon="${escapeAttr(icon)}"></ha-icon>
    </button>
  </div>`;

/** `onAdd` gets each line: on Enter, the button, or pasting several lines. */
const wireAddLine = (root, onAdd) => {
  const input = root.querySelector('[data-isl="input"]');
  const add = () => {
    const text = input.value.trim();
    input.value = "";
    if (text) onAdd(text);
  };
  input.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    add();
  });
  input.addEventListener("paste", (e) => {
    const lines = (e.clipboardData?.getData("text") || "")
      .split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    if (lines.length < 2) return;
    e.preventDefault();
    lines.forEach((line) => onAdd(line));
  });
  root.querySelector('[data-isl="add"]').addEventListener("click", add);
};

const HANDLE = '[data-isl-action="drag"]';

/** The three dots on rows and tiles, which open a menu. */
const dotsHtml = (t) => `
  <button type="button" class="isl-dots" data-isl-action="menu"
    aria-haspopup="menu" title="${escapeAttr(t("more"))}" aria-label="${escapeAttr(t("more"))}">
    <ha-icon icon="mdi:dots-vertical"></ha-icon>
  </button>`;

/**
 * Open the menu of a row's or tile's three dots: [{icon, text, danger, run}]. It
 * covers the page, unseen, so a tap beside it closes it and does nothing else.
 */
const openMenu = (dots, items) => {
  const card = dots.closest("ha-card");
  const uid = dots.closest("[data-uid]").getAttribute("data-uid");
  const menu = document.createElement("div");
  menu.className = "isl-menu";
  menu.innerHTML = `<div role="menu">${items.map(({ icon, text, danger }) => `
    <button type="button" role="menuitem" class="${danger ? "danger" : ""}">
      <ha-icon icon="${icon}"></ha-icon><span>${escapeHtml(text)}</span></button>`).join("")}
  </div>`;
  const box = menu.firstElementChild;
  const rows = [...box.children];
  const close = () => {
    window.removeEventListener("scroll", close, true);
    window.removeEventListener("resize", close);
    menu.remove();
  };
  const back = () => { // the list may have been drawn again meanwhile
    close();
    card.querySelector(`[data-uid="${CSS.escape(uid)}"] [data-isl-action="menu"]`)
      ?.focus({ preventScroll: true });
  };
  menu.addEventListener("click", (e) => {
    const item = items[rows.indexOf(e.target.closest("[role=menuitem]"))];
    if (item) { close(); item.run(); } else if (!box.contains(e.target)) back();
  });
  menu.addEventListener("keydown", (e) => {
    const at = rows.indexOf(e.target);
    const to = {
      ArrowDown: (at + 1) % rows.length,
      ArrowUp: (at + rows.length - 1) % rows.length,
      Home: 0,
      End: rows.length - 1,
    }[e.key];
    if (to === undefined && e.key !== "Escape" && e.key !== "Tab") return;
    e.preventDefault();
    e.stopPropagation();
    if (to === undefined) back();
    else rows[to].focus();
  });
  card.append(menu);
  // Above everything else on the page, also where a theme blurs the cards.
  if (menu.showPopover) {
    menu.setAttribute("popover", "manual");
    menu.showPopover();
  }
  const at = dots.getBoundingClientRect();
  const { offsetWidth: width, offsetHeight: height } = box;
  const left = Math.min(at.right - width, window.innerWidth - width - 8);
  const below = at.bottom + height + 8 <= window.innerHeight;
  box.style.left = `${Math.max(8, left)}px`;
  box.style.top = `${Math.max(8, below ? at.bottom : at.top - height)}px`;
  rows[0].focus({ preventScroll: true });
  window.addEventListener("scroll", close, true);
  window.addEventListener("resize", close);
};

/** The handle that rows and tiles are dragged by. */
const handleHtml = (t) => `
  <button type="button" class="isl-handle" data-isl-action="drag"
    title="${escapeAttr(t("drag_title"))}" aria-label="${escapeAttr(t("drag_aria"))}">
    <ha-icon icon="mdi:drag-vertical"></ha-icon>
  </button>`;

/**
 * Dragging by a handle, or moving with the arrow keys: rows up and down,
 * tiles (`columns` is set) in every direction. What is sorted are the
 * children of one element that have a `data-uid`.
 *
 * `onMove(id, before)`: the id that `id` now stands before (null: last).
 * `onCancel()`: draw again; the order on screen may not be the real one.
 */
class IslSorter {
  constructor({ columns, onMove, onCancel }) {
    this._columns = columns;
    this._onMove = onMove;
    this._onCancel = onCancel;
    this._drag = null;
  }

  /** While true, the owner must not draw again; the end of the drag does. */
  get active() { return !!this._drag; }

  cancel() {
    if (this._drag) this._end(false);
  }

  /**
   * Draw with `draw`, and keep the focus on the button that has it. If its row
   * is gone, the one that took its place gets it.
   */
  static keepFocus(root, draw) {
    const items = () => [...root.querySelectorAll("[data-uid]")];
    const button = root.querySelector("[data-uid] [data-isl-action]:focus");
    const item = button?.closest("[data-uid]");
    const at = items().indexOf(item);
    draw();
    if (!button) return;
    const id = item.getAttribute("data-uid");
    const now = items();
    (now.find((el) => el.getAttribute("data-uid") === id) ?? now[at] ?? now[at - 1])
      ?.querySelector(`[data-isl-action="${button.getAttribute("data-isl-action")}"]`)
      ?.focus({ preventScroll: true });
  }

  _items(list) {
    return [...list.children].filter((el) => el.hasAttribute("data-uid"));
  }

  _order(list) {
    return this._items(list).map((el) => el.getAttribute("data-uid"));
  }

  _moved(id, order) {
    this._onMove(id, order[order.indexOf(id) + 1] ?? null);
  }

  wire(item) {
    const handle = item.querySelector(HANDLE);
    if (!handle) return;
    // Pointer Events give one code path for mouse, touch and pen.
    // `touch-action: none` on the handle (CSS) stops the browser from
    // claiming the gesture for scrolling / pull-to-refresh.
    handle.addEventListener("pointerdown", (e) => this._start(e, handle, item));
    // Belt and braces for WebViews that don't fully honour touch-action.
    handle.addEventListener(
      "touchmove",
      (e) => { if (this._drag) e.preventDefault(); },
      { passive: false }
    );
    handle.addEventListener("contextmenu", (e) => e.preventDefault());
    handle.addEventListener("keydown", (e) => {
      const line = this._columns?.() ?? 1;
      const step = {
        ArrowUp: -line, ArrowDown: line,
        ...(this._columns && { ArrowLeft: -1, ArrowRight: 1 }),
      }[e.key];
      if (!step) return;
      e.preventDefault();
      const order = this._order(item.parentElement);
      const id = item.getAttribute("data-uid");
      const from = order.indexOf(id);
      const to = from + step;
      if (!order[to]) return;
      order.splice(to, 0, ...order.splice(from, 1));
      this._moved(id, order);
    });
  }

  _start(e, handle, item) {
    if (this._drag) return;
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault();
    const list = item.parentElement;
    const rect = item.getBoundingClientRect();
    const d = {
      pointerId: e.pointerId,
      handle, item, list,
      grabX: e.clientX - rect.left,
      grabY: e.clientY - rect.top,
      x: e.clientX,
      y: e.clientY,
      started: false,
      startOrder: JSON.stringify(this._order(list)),
      scroller: findScrollParent(list),
      raf: 0,
    };
    d.onMove = (ev) => {
      if (ev.pointerId !== d.pointerId) return;
      ev.preventDefault();
      if (!d.started) {
        if (Math.hypot(ev.clientX - d.x, ev.clientY - d.y) < 5) return;
        this._show();
      }
      d.x = ev.clientX;
      d.y = ev.clientY;
      this._update();
    };
    d.onUp = (ev) => {
      if (ev.pointerId !== d.pointerId) return;
      this._end(ev.type === "pointerup");
    };
    d.tick = () => {
      this._autoScroll();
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
  }

  _show() {
    const d = this._drag;
    d.started = true;
    d.item.classList.add("isl-dragging");
    d.list.classList.add("isl-sorting");
    d.raf = requestAnimationFrame(d.tick);
  }

  /** Where the dragged item is held, kept inside the list. */
  _held() {
    const { item, list, x, y, grabX, grabY } = this._drag;
    const box = list.getBoundingClientRect();
    const keep = (value, min, max) => Math.min(Math.max(value, min), max);
    return {
      left: keep(x - grabX, box.left, box.right - item.offsetWidth),
      top: keep(y - grabY, box.top, box.bottom - item.offsetHeight),
    };
  }

  _update() {
    const d = this._drag;
    if (!d) return;
    const { item } = d;
    item.style.transform = "";
    if (this._columns) this._placeTile();
    else this._placeRow();
    const { left, top } = this._held();
    const natural = item.getBoundingClientRect();
    const dx = this._columns ? left - natural.left : 0;
    item.style.transform = `translate(${dx}px, ${top - natural.top}px)`;
  }

  // Both always move the *neighbours*, never the dragged item: re-parenting
  // that detaches its handle, which releases pointer capture.

  /** Swap with any neighbour whose midpoint the pointer has crossed. */
  _placeRow() {
    const { item, list, y } = this._drag;
    const canPass = (el) => el?.hasAttribute("data-uid");
    for (let moved = true; moved; ) {
      moved = false;
      const prev = item.previousElementSibling;
      const next = item.nextElementSibling;
      if (canPass(prev)) {
        const r = prev.getBoundingClientRect();
        if (y < r.top + r.height / 2) {
          list.insertBefore(prev, item.nextElementSibling);
          moved = true;
          continue;
        }
      }
      if (canPass(next)) {
        const r = next.getBoundingClientRect();
        if (y > r.top + r.height / 2) {
          list.insertBefore(next, item);
          moved = true;
        }
      }
    }
  }

  /** Take the place that the dragged tile is nearest to. */
  _placeTile() {
    const { item, list } = this._drag;
    const { left, top } = this._held();
    const items = this._items(list);
    const away = items.map((el) => {
      const r = el.getBoundingClientRect();
      return Math.hypot(r.left - left, r.top - top);
    });
    const from = items.indexOf(item);
    const to = away.indexOf(Math.min(...away));
    if (to > from) {
      items.slice(from + 1, to + 1).forEach((el) => list.insertBefore(el, item));
    } else {
      const after = item.nextElementSibling;
      items.slice(to, from).forEach((el) => list.insertBefore(el, after));
    }
  }

  _autoScroll() {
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
    this._update();
  }

  _end(commit) {
    const d = this._drag;
    this._drag = null;
    cancelAnimationFrame(d.raf);
    window.removeEventListener("pointermove", d.onMove, true);
    window.removeEventListener("pointerup", d.onUp, true);
    window.removeEventListener("pointercancel", d.onUp, true);
    try { d.handle.releasePointerCapture(d.pointerId); } catch (_) { /* ignore */ }
    d.item.style.transform = "";
    d.item.classList.remove("isl-dragging");
    d.list.classList.remove("isl-sorting");

    const order = this._order(d.list);
    if (commit && JSON.stringify(order) !== d.startOrder) {
      this._moved(d.item.getAttribute("data-uid"), order);
    } else {
      this._onCancel(); // also applies an update that came during the drag
    }
  }
}

/** Saves and closes the text being changed in a row. One at a time, on all cards. */
let closeText = null;

/**
 * The rows themselves, for the shopping list and a recipe's ingredients: drag
 * handle, circle, item, and three dots with a menu to edit or remove it. The
 * circle ticks the item off, and a tap on the item changes its text; without
 * `onToggle` there is no circle. Handlers get the row (see makeRow).
 */
class IslRows {
  constructor(el, handlers) {
    // Leaving a text draws the rows again, and a button that is drawn again
    // while it is pressed gets no click. So the text stays until the click,
    // which closes it.
    el.addEventListener("mousedown", (e) => {
      if (closeText && e.target.closest("button")) e.preventDefault();
    });
    this._el = el;
    this._on = handlers;
    this._rows = [];
    this._options = {};
    this._editingId = null;
    this.hasHandles = false; // on the rows now shown
    this._sorter = new IslSorter({
      onMove: (id, before) => this._on.onMove(this._row(id), this._row(before)),
      onCancel: () => this.render(),
    });
  }

  _row(id) { return this._rows.find((r) => r.id === id) ?? null; }

  /** Show `rows`; without arguments, the latest ones again. */
  render(rows = this._rows, options = this._options) {
    this._rows = rows;
    this._options = options;
    // Never rebuild the rows during a drag or while a text is being edited:
    // the end of either does it.
    if (this._sorter.active || this._input()) return;
    const { t, draggable, emptyText } = options;
    this.hasHandles = !!draggable && rows.length > 1;
    if (!rows.length) {
      this._el.innerHTML = emptyText
        ? `<div class="isl-empty">${escapeHtml(emptyText)}</div>` : "";
      return;
    }
    const circleHtml = (row) => `
      <button type="button" class="isl-toggle" data-isl-action="toggle" role="checkbox"
        aria-checked="${row.done}" aria-label="${escapeAttr(row.text)}">
        <span class="isl-circle"></span>
      </button>`;
    const textHtml = (row) => (this._editingId === row.id ? `
      <input type="text" class="isl-input isl-summary-input" data-isl-action="rename"
        value="${escapeAttr(row.text)}" aria-label="${escapeAttr(t("edit_item"))}" autocomplete="off" />` : `
      <button type="button" class="isl-summary" data-isl-action="edit"
        aria-label="${escapeAttr(`${t("edit_item")}: ${row.text}`)}">${itemHtml(row)}</button>`);
    const rowHtml = (row) => `
      <div class="isl-row ${row.done ? "isl-row--done" : ""}" data-uid="${escapeAttr(row.id)}">
        ${this.hasHandles ? handleHtml(t) : ""}
        ${this._on.onToggle ? circleHtml(row) : ""}
        ${textHtml(row)}
        ${dotsHtml(t)}
      </div>`;
    IslSorter.keepFocus(this._el, () => { this._el.innerHTML = rows.map(rowHtml).join(""); });
    this._el.querySelectorAll(":scope > .isl-row").forEach((el, i) => this._wire(el, rows[i]));
  }

  cancelDrag() {
    this._sorter.cancel();
  }

  _input() {
    return this._editingId === null ? null : this._el.querySelector(".isl-summary-input");
  }

  _button(id, action) {
    return this._el.querySelector(
      `[data-uid="${CSS.escape(id)}"] [data-isl-action="${action}"]`
    );
  }

  _edit(id) {
    closeText?.();
    this._editingId = id;
    this.render();
    const input = this._input();
    input?.focus();
    input?.select();
    if (!input) this._editingId = null; // removed elsewhere meanwhile
  }

  _wire(el, row) {
    const part = (action) => el.querySelector(`[data-isl-action="${action}"]`);
    const { t, removeText } = this._options;
    const input = part("rename");
    part("toggle")?.addEventListener("click", () => {
      const tick = () => this._on.onToggle(this._row(row.id) ?? row);
      const saved = closeText?.();
      // Its own new text can change which items the row stands for.
      if (input && saved) saved.then(tick);
      else tick();
    });
    part("edit")?.addEventListener("click", () => this._edit(row.id));
    this._sorter.wire(el);
    part("menu").addEventListener("click", () => {
      closeText?.();
      openMenu(this._button(row.id, "menu"), [
        { icon: "mdi:pencil", text: t("edit_item"), run: () => this._edit(row.id) },
        {
          icon: "mdi:close", text: removeText, danger: true,
          run: () => this._on.onRemove(this._row(row.id) ?? row),
        },
      ]);
    });
    if (!input) return;
    // Rendering removes the input, which fires `blur` as well: only the
    // first of Enter, Escape and blur counts.
    let done = false;
    const finish = (save) => {
      if (done) return undefined;
      done = true;
      closeText = null;
      this._editingId = null;
      const text = input.value.trim();
      const now = this._row(row.id);
      const saved = save && now && text && text !== row.text
        ? this._on.onRename(now, text) : undefined;
      this.render();
      return saved;
    };
    closeText = () => finish(true);
    input.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      finish(e.key === "Enter");
      this._button(row.id, "edit")?.focus({ preventScroll: true });
    });
    input.addEventListener("blur", () => finish(true));
  }
}

/**
 * One size and one look for each kind of control, on all cards, in the menu
 * and in the form. Texts have three sizes, Home Assistant's own, so they
 * follow the theme; heights are least heights, so larger text makes them grow.
 */
const SHARED_STYLES = `
  .isl-card-root {
    --isl-edge: 16px; /* from the rows to the edge */
    display: flex; flex-direction: column; gap: 12px;
    padding: var(--isl-edge); box-sizing: border-box;
  }
  .isl-card-root, .isl-menu {
    font-size: var(--ha-font-size-m, 14px); line-height: calc(20 / 14);
    color: var(--primary-text-color);
  }
  .isl-note, .isl-tile-sub, .isl-form label > span, .isl-form-label {
    font-size: var(--ha-font-size-s, 12px); line-height: calc(16 / 12); font-weight: 400;
    color: var(--secondary-text-color);
  }

  /* The top of a card */
  .isl-top { display: flex; align-items: center; gap: 8px; min-height: 44px; }
  .isl-top > ha-icon { flex: none; --mdc-icon-size: 20px; color: var(--primary-color); }
  .isl-top-text { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .isl-title { font-size: var(--ha-font-size-l, 16px); line-height: calc(24 / 16); font-weight: 700; }
  .isl-count { color: var(--secondary-text-color); }
  .isl-count strong { color: var(--primary-text-color); font-weight: 700; }
  .isl-round-btn {
    position: relative; flex: none; box-sizing: border-box;
    min-width: 44px; min-height: 44px; padding: 0;
    display: inline-flex; align-items: center; justify-content: center;
    background: var(--card-background-color);
    color: var(--primary-text-color);
    border: 1px solid var(--divider-color);
    border-radius: 22px; cursor: pointer; font: inherit; font-weight: 600;
  }
  .isl-round-btn::after { content: ""; position: absolute; inset: -3px; } /* 48 to hit */
  .isl-round-btn.active { padding: 0 16px; color: var(--primary-color); }
  .isl-round-btn:hover:not([disabled]) { color: var(--primary-color); border-color: var(--primary-color); }
  .isl-round-btn[disabled] { opacity: 0.4; cursor: default; }
  .isl-round-btn ha-icon { --mdc-icon-size: 20px; }
  .isl-round-btn.busy { cursor: progress; opacity: 0.7; }
  .isl-round-btn.busy ha-icon { animation: isl-ai-spin 0.9s linear infinite; }
  @keyframes isl-ai-spin { to { transform: rotate(360deg); } }

  /* What one types in, and the button beside it */
  .isl-input {
    flex: 1; min-width: 0; min-height: 44px; box-sizing: border-box;
    padding: 0 12px; border: 1px solid var(--divider-color); border-radius: 8px;
    background: var(--card-background-color); color: var(--primary-text-color);
    font: inherit; font-weight: 400; outline: none;
  }
  select.isl-input { padding: 0 8px; } /* browsers add 4 of their own */
  .isl-input::placeholder { color: var(--secondary-text-color); opacity: 1; }
  .isl-input:focus { border-color: var(--primary-color); }
  .isl-add-row { display: flex; gap: 8px; }
  .isl-add-btn {
    background: var(--isl-fill, var(--primary-color));
    color: var(--isl-on-fill, var(--text-primary-color, #fff));
    border: none; border-radius: 8px; width: 44px; min-height: 44px; padding: 0;
    flex: none; cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center;
  }
  .isl-add-btn ha-icon { --mdc-icon-size: 20px; }

  /* Rows */
  .isl-list { display: flex; flex-direction: column; }
  .isl-empty { color: var(--secondary-text-color); padding: 6px 0; }
  .isl-row {
    position: relative; isolation: isolate;
    display: flex; align-items: center; min-height: 48px;
    border-bottom: 1px solid var(--divider-color);
  }
  .isl-row:last-child { border-bottom: none; }
  .isl-row--done .isl-name { text-decoration: line-through; color: var(--secondary-text-color); }
  .isl-summary {
    flex: 1; min-width: 0; min-height: 48px; box-sizing: border-box;
    display: flex; align-items: center;
    padding: 10px 0; border: none; border-radius: 8px;
    background: transparent; color: inherit; font: inherit; text-align: start;
  }
  /* All that is left of the text ticks: 42 wide beside a handle. */
  .isl-toggle {
    flex: none; align-self: stretch; min-height: 48px; box-sizing: border-box;
    display: inline-flex; align-items: center; isolation: isolate;
    padding: 0; padding-inline: 8px 12px;
    background: transparent; border: none; border-radius: 8px; color: inherit;
  }
  .isl-summary, .isl-toggle { cursor: pointer; -webkit-tap-highlight-color: transparent; }
  /* What is pressed: the whole row for the text, a round ground for the circle. */
  .isl-summary::before, .isl-circle::before {
    content: ""; position: absolute; z-index: -1; pointer-events: none;
  }
  .isl-summary::before { inset: 0 calc(-1 * var(--isl-edge)); }
  .isl-circle::before { inset: -11px; border-radius: 50%; }
  .isl-summary:active::before, .isl-toggle:active .isl-circle::before {
    background: var(--isl-pressed, var(--secondary-background-color));
  }
  @media (hover: hover) {
    .isl-summary:hover::before, .isl-toggle:hover .isl-circle::before {
      background: var(--isl-pressed, var(--secondary-background-color));
    }
  }
  .isl-text { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .isl-name { font-weight: 500; overflow-wrap: anywhere; }
  .isl-note { overflow-wrap: anywhere; }
  .isl-circle {
    flex: none; width: 22px; height: 22px; box-sizing: border-box;
    border: 2px solid var(--secondary-text-color); border-radius: 50%;
    position: relative;
  }
  /* Without a handle, the circle stands at the card's edge, but not what one
     hits: 48 wide, as the handle is. */
  .isl-toggle:first-child { margin-inline-start: -14px; padding-inline-start: 14px; }
  /* Rows without handles, below some that have them. */
  .isl-indent .isl-toggle:first-child { padding-inline-start: 56px; }
  .isl-row--done .isl-circle { background: var(--success-color); border-color: var(--success-color); }
  .isl-row--done .isl-circle::after {
    content: ""; position: absolute; left: 6px; top: 2px; width: 4px; height: 9px;
    border: solid var(--card-background-color, #fff);
    border-width: 0 2px 2px 0; transform: rotate(45deg);
  }
  .isl-handle, .isl-dots {
    flex: none; display: inline-flex; align-items: center; justify-content: center;
    width: 48px; height: 48px; padding: 0;
    background: transparent; border: none; border-radius: 8px;
    color: var(--secondary-text-color); cursor: pointer;
  }
  /* The sign, not what one hits, stands at the card's edge. */
  .isl-dots { margin-inline-end: -14px; }
  .isl-handle {
    margin-inline-start: -14px; cursor: grab;
    touch-action: none; user-select: none; -webkit-user-select: none;
    -webkit-touch-callout: none; -webkit-tap-highlight-color: transparent;
  }
  .isl-handle:hover, .isl-dots:hover { color: var(--primary-text-color); }
  .isl-handle ha-icon, .isl-dots ha-icon { --mdc-icon-size: 20px; pointer-events: none; }

  /* The basket: 22 below the list, 7 above its own rows */
  .isl-basket { margin-top: 10px; }
  .isl-basket-head {
    display: flex; align-items: center; justify-content: space-between;
    min-height: 24px; margin-bottom: 7px; font-weight: 600;
    color: var(--secondary-text-color);
  }
  .isl-clear {
    position: relative; min-height: 24px; padding: 0;
    background: none; border: none; border-radius: 8px; cursor: pointer;
    font: inherit; color: var(--primary-color);
  }
  /* 48 to hit, more of it above: clearing can't be undone, so none of it
     lies over the first row. */
  .isl-clear::after { content: ""; position: absolute; inset: -17px -12px -7px; }
  .isl-more {
    display: flex; align-items: center; gap: 13px;
    width: 100%; min-height: 48px; box-sizing: border-box;
    padding: 0; padding-inline-start: 1px;
    background: none; border: none; border-radius: 8px; cursor: pointer;
    font: inherit; font-weight: 500; text-align: start; color: var(--primary-color);
  }
  .isl-more[hidden] { display: none; }
  .isl-more ha-icon { flex: none; --mdc-icon-size: 20px; }
  .isl-indent .isl-more { padding-inline-start: 43px; }

  .isl-round-btn:focus-visible, .isl-clear:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px;
  }
  .isl-summary:focus-visible, .isl-toggle:focus-visible, .isl-handle:focus-visible, .isl-dots:focus-visible,
  .isl-more:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: -2px;
  }

  /* The menu of the three dots */
  .isl-menu {
    position: fixed; inset: 0; z-index: 10; width: auto; height: auto;
    margin: 0; padding: 0; border: none; background: none; overflow: hidden;
  }
  .isl-menu > div {
    position: absolute; min-width: 190px; max-width: calc(100vw - 16px);
    box-sizing: border-box; padding: 4px 0; overflow: hidden;
    /* Without a theme of ours: the card's colour, but never see-through. */
    background: var(--isl-raised,
      linear-gradient(var(--card-background-color), var(--card-background-color)),
      var(--primary-background-color, #fff));
    border: 1px solid var(--divider-color); border-radius: 12px;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
  }
  .isl-menu button {
    display: flex; align-items: center; gap: 12px;
    width: 100%; min-height: 44px; padding: 0 16px;
    background: none; border: none; font: inherit; font-weight: 400; text-align: start;
    color: var(--primary-text-color); cursor: pointer;
  }
  .isl-menu ha-icon { flex: none; --mdc-icon-size: 20px; }
  .isl-menu button.danger { color: var(--error-color); }
  .isl-menu button:hover, .isl-menu button:focus-visible {
    background: var(--secondary-background-color); outline: none;
  }

  .isl-sorting { user-select: none; -webkit-user-select: none; cursor: grabbing; }
  .isl-sorting .isl-handle { cursor: grabbing; }
  .isl-dragging {
    position: relative; z-index: 2;
    background: var(--card-background-color);
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.18);
  }
  .isl-row.isl-dragging { border-radius: 8px; border-bottom-color: transparent; }
`;

/* ------------------------------------------------------------------ */
/*  Shared CSS for tile boards (quick-add + recipes)                   */
/* ------------------------------------------------------------------ */

const TILE_BOARD_STYLES = `
  ${SHARED_STYLES}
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
  .isl-tile-name { max-width: 100%; text-align: center; font-weight: 500; overflow-wrap: anywhere; }

  .isl-tile.isl-dragging { transition: none; }
  .isl-tile .isl-handle, .isl-tile .isl-dots {
    position: absolute; top: 0; width: min(48px, 50%); margin: 0;
    color: var(--primary-text-color);
  }
  .isl-tile .isl-handle { left: 0; }
  .isl-tile .isl-dots { right: 0; }
  .isl-tile .isl-handle ha-icon, .isl-tile .isl-dots ha-icon { --mdc-icon-size: 20px; color: inherit; }

  .isl-add-tile {
    border-style: dashed;
    color: var(--secondary-text-color);
    background: transparent;
  }
  .isl-add-tile ha-icon { color: var(--secondary-text-color); }

  /* The form of a tile or recipe */
  .isl-form {
    --isl-edge: 12px; --isl-pressed: var(--card-background-color);
    display: flex; flex-direction: column; gap: 12px;
    padding: var(--isl-edge);
    border: 1px solid var(--divider-color);
    border-radius: 12px;
    background: var(--secondary-background-color);
  }
  .isl-form label, .isl-form-field { display: flex; flex-direction: column; gap: 4px; }
  .isl-form label > .isl-input { flex: none; width: 100%; }
  .isl-form-actions { display: flex; gap: 8px; }
  .isl-btn {
    flex: 1; min-width: 0; min-height: 44px; box-sizing: border-box; padding: 0 12px;
    border: 1px solid var(--divider-color); border-radius: 8px;
    background: var(--card-background-color); color: var(--primary-text-color);
    font: inherit; font-weight: 600; cursor: pointer;
  }
  .isl-btn:hover { background: var(--secondary-background-color); }
  .isl-btn.primary {
    background: var(--isl-fill, var(--primary-color));
    color: var(--isl-on-fill, var(--text-primary-color, #fff));
    border-color: transparent;
  }
  .isl-btn:focus-visible, .isl-add-btn:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px;
  }
`;

/* ------------------------------------------------------------------ */
/*  List card                                                          */
/* ------------------------------------------------------------------ */

const LIST_DEFAULTS = {
  list_id: "",
  theme: DEFAULT_THEME,
  title: "",
  display_order: "manual",
  show_count: true,
  // "auto" = the list's language, else the viewer's HA language.
  language: "auto",
  // Text options: "" = the translated default (see I18N).
  count_template: "",
  list_heading_icon: "", // by the list's name
  add_placeholder: "",
  add_button_icon: "mdi:plus",
  add_button_label: "",
  remove_label: "",
  empty_list_text: "",
  clear_completed: true,
  clear_completed_label: "",
  // The AI sort button; which shop, and whether it shows, is set up for the
  // list in the integration (see _shop).
  ai_sort_label: "",
  ai_sort_icon: "mdi:creation",
  // Undo button: last 10 completions, renames, quick-adds and
  // recipe adds on this list, kept by the backend for all cards/devices.
  show_undo: true,
  undo_icon: "mdi:undo",
};

/**
 * Before 3.9.0 the list had a heading of its own, besides the title, and
 * `hide_completed`, which is now a setting of the list in the integration.
 */
const upToDate = ({ list_heading, hide_completed, ...config }) =>
  ({ ...config, title: config.title || list_heading || "" });

/** The name a list gets by default is the integration's, so it is translated. */
const listName = (lang, name) =>
  (!name || name === "Intelligent Shopping List" ? tr(lang, "list_name") : name);

class IntelligentShoppingListCard extends IslBaseCard {
  static getConfigElement() { return createEditor(EDITOR_LIST); }
  static getStubConfig(hass) { return stubConfig(hass); }

  constructor() {
    super();
    this._rows = null; // IslRows, once rendered
    this._basket = null; // the same, for completed items
    this._basketOpen = false; // "Show more" was tapped
    this._ahead = new Map(); // uid -> what is shown before it is saved
    this._letGo = null; // ends _keepPlace
    this._aiBusy = false;
    this._undoBusy = false;
  }

  _normalizeConfig(config) {
    return { ...LIST_DEFAULTS, ...upToDate(config) };
  }

  disconnectedCallback() {
    this._rows?.cancelDrag();
    this._letGo?.();
    super.disconnectedCallback();
  }

  _canReorder() {
    return this._config?.display_order === "manual";
  }

  _textDefaults() {
    return {
      count_template: "count_template",
      add_placeholder: "add_placeholder",
      add_button_label: "add_button_label",
      remove_label: "remove_label",
      empty_list_text: "empty_list_text",
      clear_completed_label: "clear_completed_label",
      ai_sort_label: "ai_sort_label",
    };
  }

  getCardSize() {
    return 3 + Math.min(8, Math.max(2, this._snap.items.length));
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

  /** The list's items, with what is on its way to Home Assistant. */
  _items() {
    return this._snap.items
      .filter((item) => this._ahead.get(item.uid) !== null)
      .map((item) => ({ ...item, ...this._ahead.get(item.uid) }));
  }

  /**
   * Show `change` to these items at once (null: gone), until `sent` is done.
   * Home Assistant sends the new list before its answer; if it refuses, the
   * items are back as they were. Lists that come meanwhile, for an earlier
   * tap, don't bring them back.
   */
  _showNow(items, change, sent) {
    const done = () => {
      items.forEach(({ uid }) => {
        if (this._ahead.get(uid) === change) this._ahead.delete(uid);
      });
      this._onSnapshot();
    };
    sent.then(done, done);
    items.forEach(({ uid }) => this._ahead.set(uid, change));
    this._keepPlace(() => this._onSnapshot());
  }

  /**
   * Draw a list that may get shorter, with everything above in its place. At
   * the end of the page the browser would pull it all down; there the card
   * keeps its height, until one has scrolled up so far that it doesn't show.
   */
  _keepPlace(draw) {
    const root = this.querySelector(".isl-card-root");
    const scroller = findScrollParent(this);
    const end = () => scroller.scrollHeight - scroller.clientHeight;
    const top = scroller.scrollTop;
    const height = root.offsetHeight;
    this._letGo?.();
    draw();
    const shorter = end();
    if (root.offsetHeight >= height || top - shorter < 1) return;
    root.style.minHeight = `${height}px`;
    const extra = end() - shorter;
    scroller.scrollTop = top;
    const onScroll = () => {
      if (scroller.scrollTop <= end() - extra) this._letGo();
    };
    window.addEventListener("scroll", onScroll, true);
    this._letGo = () => {
      this._letGo = null;
      window.removeEventListener("scroll", onScroll, true);
      root.style.minHeight = "";
    };
  }

  /** Tick a row's items off, or back on; `label` names them in the undo. */
  _toggle({ items, text: label }) {
    const status =
      items[0].status === "completed" ? "needs_action" : "completed";
    const oneByOne = () =>
      Promise.all(items.map(({ uid }) => this._send("update", { uid, status })));
    const sent = items.length === 1
      ? oneByOne()
      : this._send("update_many", { uids: items.map((i) => i.uid), status, label })
        .catch((e) => {
          // A backend older than 3.9.0: one undo step per item instead.
          if ((e?.code || e?.error?.code) === "unknown_command") return oneByOne();
          throw e;
        });
    sent.catch((e) => console.error("isl update failed", e));
    // Together one row, first in the basket.
    this._showNow(
      items, { status, batch: items[0].uid, rev: Number.MAX_SAFE_INTEGER }, sent
    );
  }

  /** Remove a row's items, as one undo step that `label` names. */
  _remove({ items, text: label }) {
    const sent = this._send("remove", { uid: items.map((i) => i.uid), label }).catch((e) => {
      // A backend older than 3.9.0: one at a time.
      if ((e?.code || e?.error?.code) !== "invalid_format") throw e;
      return Promise.all(items.map(({ uid }) => this._send("remove", { uid })));
    });
    sent.catch((e) => console.error("isl remove failed", e));
    this._showNow(items, null, sent);
  }

  /** Give a row a new text. For added-up items it replaces the total. */
  _rename(row, summary) {
    const [first, ...others] = row.items;
    const update = () => this._send("update", { uid: first.uid, summary });
    const sent = !others.length
      ? update()
      : this._send("replace", {
        uids: row.items.map((i) => i.uid), summary, label: row.text,
      }).catch((e) => {
        // A backend older than 3.9.0: the first item takes the new text.
        if ((e?.code || e?.error?.code) !== "unknown_command") throw e;
        return Promise.all([
          update(), ...others.map(({ uid }) => this._send("remove", { uid })),
        ]);
      });
    return sent.catch((e) => console.error("isl rename failed", e));
  }

  _clearCompleted() {
    this._send("clear_completed").catch((e) =>
      console.error("isl clear failed", e)
    );
  }

  /**
   * The shop this list is sorted for: {shop, ai_sort}. Set in the
   * integration's settings, so it is the same on every dashboard. The card's
   * own `ai_sort` and `ai_sort_key`, from before 3.9.0, count only while the
   * list was never set up there.
   */
  _shop() {
    const { ai_sort, ai_sort_key } = this._config || {};
    return this._snap.shop_setup
      || { shop: ai_sort ? String(ai_sort_key || "").trim() : "", ai_sort };
  }

  _setup() {
    const { shop, ai_sort } = this._shop();
    return JSON.stringify([this._lang(), this._snap.name, shop, ai_sort]);
  }

  /* ----- AI sort ----- */

  _aiEnabled() {
    const { shop, ai_sort } = this._shop();
    return !!(shop && ai_sort);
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
    const { shop: key } = this._shop();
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

  /** Move all items of `row` to before those of `before` (null: last). */
  _move(row, before) {
    // Shown at once — mirrors ListManager.move_items — so the row does not
    // snap back while the round-trip is in flight.
    const own = new Set(row.items.map((i) => i.uid));
    const rest = this._snap.items.filter((i) => !own.has(i.uid));
    const beforeUid = before?.id ?? null;
    const at = before ? rest.findIndex((i) => i.uid === beforeUid) : rest.length;
    rest.splice(at, 0, ...row.items);
    this._snap = { ...this._snap, items: rest };
    this._renderList();
    const uids = row.items.map((i) => i.uid);
    const move = (uid) => this._send("move", { uid, before_uid: beforeUid });
    move(uids.length > 1 ? uids : uids[0]).catch((e) => {
      // A backend older than 3.9.0: one item at a time.
      if ((e?.code || e?.error?.code) !== "invalid_format") throw e;
      return Promise.all(uids.map(move));
    }).catch((e) => {
      console.error("isl move failed", e);
      const code = e?.code || e?.error?.code;
      if (code === "unknown_command") {
        this._notify(this._t("needs_restart_move"));
      }
      this._subscribe(); // resync the canonical order from the backend
    });
  }

  _render() {
    if (!this._config) return;
    this._rows?.cancelDrag();
    const cfg = this._config;
    this._renderedSetup = this._setup();
    const button = (name, icon, label) => `
      <button type="button" class="isl-round-btn" data-isl="${name}"
        title="${escapeAttr(label)}" aria-label="${escapeAttr(label)}">
        <ha-icon icon="${escapeAttr(icon)}"></ha-icon>
      </button>`;

    this.innerHTML = `
      <ha-card>
        <style>${SHARED_STYLES}</style>
        <div class="isl-card-root">
          <div class="isl-top">
            ${cfg.list_heading_icon ? `<ha-icon icon="${escapeAttr(cfg.list_heading_icon)}"></ha-icon>` : ""}
            <div class="isl-top-text">
              <div class="isl-title">${escapeHtml(cfg.title || listName(this._lang(), this._snap.name))}</div>
              <div class="isl-count" data-isl="count"></div>
            </div>
            ${this._undoEnabled() ? button("undo", cfg.undo_icon || "mdi:undo", this._t("undo_none")) : ""}
            ${this._aiEnabled() ? button("ai-sort", cfg.ai_sort_icon || "mdi:creation", this._txt("ai_sort_label")) : ""}
          </div>
          ${addLineHtml({
            placeholder: this._txt("add_placeholder"),
            label: this._txt("add_button_label"),
            icon: cfg.add_button_icon,
          })}
          <div class="isl-list" data-isl="list"></div>
          <div class="isl-basket" data-isl="basket" hidden>
            <div class="isl-basket-head">
              <span>${escapeHtml(this._t("basket"))}</span>
              ${cfg.clear_completed ? `
                <button type="button" class="isl-clear" data-isl="clear">${escapeHtml(this._txt("clear_completed_label"))}</button>` : ""}
            </div>
            <div class="isl-list" data-isl="basket-list"></div>
            <button type="button" class="isl-more" data-isl="more" hidden></button>
          </div>
        </div>
      </ha-card>
    `;

    wireAddLine(this, (text) => this._addItem(text));
    const handlers = {
      onToggle: (row) => this._toggle(row),
      onRemove: (row) => this._remove(row),
      onRename: (row, text) => this._rename(row, text),
      onMove: (row, place) => this._move(row, place),
    };
    this._rows = new IslRows(this.querySelector('[data-isl="list"]'), handlers);
    this._basket = new IslRows(this.querySelector('[data-isl="basket-list"]'), handlers);
    const wire = (name, run) =>
      this.querySelector(`[data-isl="${name}"]`)?.addEventListener("click", run);
    wire("clear", () => this._clearCompleted());
    wire("more", () => {
      this._basketOpen = !this._basketOpen;
      this._renderList();
    });
    wire("undo", () => this._undo());
    wire("ai-sort", () => this._aiSort());

    this._rendered = true;
    this._setAiBusy(this._aiBusy);
    this._onSnapshot();
  }

  /** "6 items · Supermarket", or the card's own text for it. */
  _renderCount() {
    if (!this._rendered) return;
    const el = this.querySelector('[data-isl="count"]');
    const { count_template, show_count } = this._config;
    const n = groupItems(
      this._lang(), this._items().filter((i) => i.status !== "completed")
    ).length;
    if (show_count && count_template) {
      el.innerHTML = renderMarkdownInline(count_template.replace(/\{count\}/g, String(n)));
    } else {
      const count = show_count && this._t(n === 1 ? "items_one" : "items_other", { n });
      el.textContent = [count, this._shop().shop].filter(Boolean).join(" · ");
    }
    el.hidden = !el.textContent;
  }

  _renderList() {
    if (!this._rendered) return;
    const cfg = this._config;
    const rows = groupItems(
      this._lang(), sortItems(this._items(), cfg.display_order),
      tileUnits(this._snap.quick_add)
    );
    const open = rows.filter((row) => !row.done);
    const done = this._snap.show_completed ? latestFirst(rows.filter((row) => row.done)) : [];
    const options = { t: (key) => this._t(key), removeText: this._txt("remove_label") };
    this._rows.render(open, {
      ...options,
      draggable: this._canReorder(),
      emptyText: this._txt("empty_list_text"),
    });
    const basket = this.querySelector('[data-isl="basket"]');
    basket.hidden = !done.length;
    // Its circles stand below the others, also when those have handles.
    basket.classList.toggle("isl-indent", this._rows.hasHandles);
    this._renderBasket(done, options);
  }

  /** The first few, and a button for the rest. */
  _renderBasket(done, options) {
    const limit = this._snap.completed_limit;
    const more = done.length - limit;
    if (more <= 0) this._basketOpen = false; // the next long basket starts folded
    this._basket.render(this._basketOpen ? done : done.slice(0, limit), options);
    const button = this.querySelector('[data-isl="more"]');
    button.hidden = more <= 0;
    button.innerHTML = `
      <ha-icon icon="mdi:chevron-${this._basketOpen ? "up" : "down"}"></ha-icon>
      <span>${escapeHtml(this._t(this._basketOpen ? "show_fewer" : "show_more", { n: more }))}</span>`;
    button.setAttribute("aria-expanded", String(this._basketOpen));
  }
}

/* ------------------------------------------------------------------ */
/*  What the quick-add and recipes cards share                         */
/* ------------------------------------------------------------------ */

class IslBoardCard extends IslBaseCard {
  constructor() {
    super();
    this._editing = false;
    this._form = null; // null | "new" | <uid>
    this._sorter = new IslSorter({
      columns: () => this._config.columns,
      onMove: (uid, before) => this._moveTile(uid, before),
      onCancel: () => this._renderBoard(),
    });
  }

  /* ----- per card type ----- */

  get _tiles() { return ""; } // the tiles' key in the snapshot
  get _type() { return ""; } // the start of their commands
  get _texts() { return {}; } // {edit, remove, create}: keys of the menu's and add tile's texts
  get _removeIcon() { return "mdi:close"; }
  _tileBody() { return ""; }
  _tileHint() { return ""; }
  _onTap() { /* override */ }

  _onSnapshot() {
    if (!this._form) this._renderBoard(); // don't wipe a half-filled form
  }

  _moveTile(uid, before_uid) {
    // Shown at once; the backend's snapshot follows.
    const all = this._snap[this._tiles];
    const rest = all.filter((t) => t.uid !== uid);
    const at = rest.findIndex((t) => t.uid === before_uid);
    rest.splice(at < 0 ? rest.length : at, 0, all.find((t) => t.uid === uid));
    this._snap = { ...this._snap, [this._tiles]: rest };
    this._renderBoard();
    this._send(`${this._type}/move`, { uid, before_uid }).catch((e) => {
      console.error("isl move failed", e);
      if ((e?.code || e?.error?.code) === "unknown_command") {
        this._notify(this._t("needs_restart_move"));
      }
      this._subscribe(); // resync the order from the backend
    });
  }

  _render() {
    this._sorter.cancel();
    const cfg = this._config;
    this._renderedSetup = this._setup();
    this.innerHTML = `
      <ha-card>
        <style>${TILE_BOARD_STYLES}</style>
        <div class="isl-card-root">
          <div class="isl-top">
            <ha-icon icon="${escapeAttr(cfg.heading_icon)}"></ha-icon>
            <div class="isl-top-text">
              <div class="isl-title">${escapeHtml(this._txt("heading"))}</div>
            </div>
            ${cfg.allow_edit ? '<button type="button" class="isl-round-btn" data-isl-action="toggle-edit"></button>' : ""}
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
    if (!btn) return;
    const show = () => {
      const label = this._t(this._editing ? "done" : "edit");
      btn.classList.toggle("active", this._editing);
      btn.title = label;
      btn.setAttribute("aria-label", label);
      btn.innerHTML = this._editing ? escapeHtml(label) : '<ha-icon icon="mdi:pencil"></ha-icon>';
    };
    btn.addEventListener("click", () => {
      this._editing = !this._editing;
      this._form = null;
      show();
      this._renderBoard();
    });
    show();
  }

  _openForm(form) {
    this._form = form;
    this._renderBoard();
  }

  async _saveForm(values) {
    if (!values.name) return;
    if (this._form === "new") await this._send(`${this._type}/create`, values);
    else await this._send(`${this._type}/update`, { uid: this._form, ...values });
    this._openForm(null);
  }

  async _deleteTile(uid) {
    const tile = this._snap[this._tiles].find((x) => x.uid === uid);
    const res = await this._send(`${this._type}/remove`, { uid });
    this._openForm(null);
    // The undo button is on another card, which may not be on this page.
    const undo_id = res?.undo_id;
    if (!undo_id || !tile) return; // backend older than 3.9.0
    this._notify(this._t(`removed_${this._type}`, { name: shorten(tile.name) }), {
      duration: 8000,
      action: {
        text: this._t("undo"),
        action: () => this._send("undo", { undo_id }).catch((e) =>
          console.error("isl undo failed", e)),
      },
    });
  }

  _renderBoard() {
    if (!this._rendered || this._sorter.active) return;
    const board = this.querySelector('[data-isl="board"]');
    if (!board) return;
    const cfg = this._config;
    const tiles = this._snap[this._tiles];

    if (this._form) {
      board.innerHTML = this._renderFormHtml();
      this._wireForm(board);
      return;
    }

    if (!tiles.length && !this._editing) {
      board.innerHTML = `<div class="isl-empty">${escapeHtml(this._txt("empty_text"))}</div>`;
      return;
    }

    const t = (key) => this._t(key);
    const tileHtml = tiles.map((tile) => `
      <div class="isl-tile" role="button" tabindex="0" data-uid="${escapeAttr(tile.uid)}"
        style="--isl-tile-color: var(--${tileColor(tile.color, cfg.default_color)}-color, var(--primary-color))"
        title="${escapeAttr(this._tileHint(tile))}">
        <ha-icon icon="${escapeAttr(tile.icon || cfg.default_icon)}"></ha-icon>
        ${this._tileBody(tile)}
        ${this._editing ? (tiles.length > 1 ? handleHtml(t) : "") + dotsHtml(t) : ""}
      </div>`).join("");
    const addTile = this._editing ? `
      <div class="isl-tile isl-add-tile" role="button" tabindex="0">
        <ha-icon icon="mdi:plus"></ha-icon>
        <span class="isl-tile-name">${escapeHtml(t(this._texts.create))}</span>
      </div>` : "";
    const html = `
      <div class="isl-grid" style="grid-template-columns: repeat(${cfg.columns}, minmax(0, 1fr))">
        ${tileHtml}${addTile}
      </div>`;
    IslSorter.keepFocus(board, () => { board.innerHTML = html; });

    board.querySelector(".isl-add-tile")?.addEventListener("click", () => this._openForm("new"));
    board.querySelectorAll(".isl-tile[data-uid]").forEach((el, i) => {
      const { uid } = tiles[i];
      if (!this._editing) {
        el.addEventListener("click", () => this._onTap(tiles[i]));
        return;
      }
      this._sorter.wire(el);
      el.querySelector('[data-isl-action="menu"]').addEventListener("click", (e) =>
        openMenu(e.currentTarget, [
          { icon: "mdi:pencil", text: t(this._texts.edit), run: () => this._openForm(uid) },
          {
            icon: this._removeIcon, text: t(this._texts.remove), danger: true,
            run: () => this._deleteTile(uid),
          },
        ]));
    });
    board.querySelectorAll(".isl-tile").forEach((el) => el.addEventListener("keydown", (e) => {
      if (e.target !== el || (e.key !== "Enter" && e.key !== " ")) return;
      e.preventDefault();
      el.click();
    }));
  }
}

/* ------------------------------------------------------------------ */
/*  Quick-add card                                                     */
/* ------------------------------------------------------------------ */

const QUICK_ADD_DEFAULTS = {
  list_id: "",
  theme: DEFAULT_THEME,
  language: "auto",
  heading: "",
  heading_icon: "mdi:pin",
  columns: 3,
  default_icon: "mdi:basket-plus",
  default_color: "primary",
  empty_text: "",
  allow_edit: true,
};

class IntelligentShoppingListQuickAddCard extends IslBoardCard {
  static getConfigElement() { return createEditor(EDITOR_QUICK_ADD); }
  static getStubConfig(hass) { return stubConfig(hass); }

  get _tiles() { return "quick_add"; }
  get _type() { return "quick_add"; }
  get _texts() { return { edit: "edit_item", remove: "remove_label", create: "add" }; }

  _tileBody(tile) {
    return `<span class="isl-tile-name">${itemHtml(makeRow(this._lang(), [tile.item || tile]))}</span>`;
  }

  _onTap(tile) { this._addItem(tile.name); }

  _normalizeConfig(config) {
    const merged = { ...QUICK_ADD_DEFAULTS, ...config };
    merged.columns = Number(merged.columns) || 3;
    return merged;
  }

  getCardSize() {
    return 2 + Math.ceil(this._snap.quick_add.length / (this._config?.columns || 3));
  }

  _textDefaults() { return { heading: "qa_heading", empty_text: "qa_empty_text" }; }

  _addItem(name) {
    const trimmed = (name || "").trim();
    if (!trimmed) return;
    // Quick-add tiles bump a count prefix when the same item is already on
    // the list, so repeated taps go from "Mælk" → "2× Mælk" → "3× Mælk".
    this._send("add_or_increment", { summary: trimmed }).catch((e) =>
      console.error("isl add_or_increment failed", e)
    );
  }

  _renderFormHtml() {
    const cfg = this._config;
    const isNew = this._form === "new";
    const tile = isNew
      ? { name: "", icon: "", color: "" }
      : (this._snap.quick_add.find((t) => t.uid === this._form) || { name: "", icon: "", color: "" });
    return `
      <div class="isl-form">
        <label>
          <span>${escapeHtml(this._t("name_required"))}</span>
          <input type="text" class="isl-input" data-form="name" value="${escapeAttr(tile.name)}" placeholder="${escapeAttr(this._t("qa_name_ph"))}" />
        </label>
        <label>
          <span>${escapeHtml(this._t("icon"))}</span>
          <ha-icon-picker data-form="icon"></ha-icon-picker>
        </label>
        <label>
          <span>${escapeHtml(this._t("color"))}</span>
          <select class="isl-input" data-form="color">
            <option value="">(${escapeHtml(colorName(this._lang(), cfg.default_color))})</option>
            ${COLOR_CHOICES.map(
              (c) => `<option value="${c}" ${c === (tile.color || "") ? "selected" : ""}>${escapeHtml(colorName(this._lang(), c))}</option>`
            ).join("")}
          </select>
        </label>
        <div class="isl-form-actions">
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
      this._saveForm(collect());
    });
    root.querySelector('[data-form-action="cancel"]').addEventListener("click", () => {
      this._form = null;
      this._renderBoard();
    });
    root.querySelector('[data-form="name"]').focus();
  }
}

/* ------------------------------------------------------------------ */
/*  Recipes card                                                       */
/* ------------------------------------------------------------------ */

const RECIPES_DEFAULTS = {
  list_id: "",
  theme: DEFAULT_THEME,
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

class IntelligentShoppingListRecipesCard extends IslBoardCard {
  static getConfigElement() { return createEditor(EDITOR_RECIPES); }
  static getStubConfig(hass) { return stubConfig(hass); }

  get _tiles() { return "recipes"; }
  get _type() { return "recipe"; }
  get _texts() { return { edit: "edit_recipe", remove: "delete_recipe", create: "new_recipe" }; }
  get _removeIcon() { return "mdi:delete-outline"; }

  _tileBody({ name, ingredients = [] }) {
    const n = ingredients.length;
    return `
      <span class="isl-tile-name">${escapeHtml(name)}</span>
      <span class="isl-tile-sub">${escapeHtml(this._t(n === 1 ? "items_one" : "items_other", { n }))}</span>`;
  }

  _tileHint({ items, ingredients = [] }) {
    return (items ? groupItems(this._lang(), items).map((i) => i.text) : ingredients).join(", ");
  }

  _onTap(recipe) { this._applyRecipe(recipe); }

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

  _renderFormHtml() {
    const cfg = this._config;
    const isNew = this._form === "new";
    const recipe = isNew
      ? { name: "", icon: "", color: "", ingredients: [] }
      : (this._snap.recipes.find((r) => r.uid === this._form) || { name: "", icon: "", color: "", ingredients: [] });
    return `
      <div class="isl-form">
        <label>
          <span>${escapeHtml(this._t("name_required"))}</span>
          <input type="text" class="isl-input" data-form="name" value="${escapeAttr(recipe.name)}" placeholder="${escapeAttr(this._t("rc_name_ph"))}" />
        </label>
        <label>
          <span>${escapeHtml(this._t("icon"))}</span>
          <ha-icon-picker data-form="icon"></ha-icon-picker>
        </label>
        <label>
          <span>${escapeHtml(this._t("color"))}</span>
          <select class="isl-input" data-form="color">
            <option value="">(${escapeHtml(colorName(this._lang(), cfg.default_color))})</option>
            ${COLOR_CHOICES.map(
              (c) => `<option value="${c}" ${c === (recipe.color || "") ? "selected" : ""}>${escapeHtml(colorName(this._lang(), c))}</option>`
            ).join("")}
          </select>
        </label>
        <div class="isl-form-field">
          <span class="isl-form-label">${escapeHtml(this._t("ingredients_label"))}</span>
          ${addLineHtml({
            placeholder: this._t("ingredients_ph"), label: this._t("add"), icon: "mdi:plus",
          })}
        </div>
        <div class="isl-list" data-isl="ingredients"></div>
        <div class="isl-form-actions">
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
    const ingredients = this._wireIngredients(root, recipe);
    root.querySelector('[data-form-action="save"]').addEventListener("click", async () => {
      this._saveForm({
        name: get("name").trim(),
        icon: get("icon").trim(),
        color: get("color").trim(),
        ingredients: await ingredients(),
      });
    });
    root.querySelector('[data-form-action="cancel"]').addEventListener("click", () => {
      this._form = null;
      this._renderBoard();
    });
    root.querySelector('[data-form="name"]').focus();
  }

  /**
   * The form's ingredients: the same rows and field as the shopping list,
   * changed here only until one saves. Returns a function for the final texts.
   */
  _wireIngredients(root, recipe) {
    let count = 0;
    const own = (item) => ({ ...item, uid: `new-${count++}` });
    let items = (recipe.items || (recipe.ingredients || []).map((summary) => ({ summary })))
      .map(own);
    const rows = new IslRows(root.querySelector('[data-isl="ingredients"]'), {
      onRemove: (row) => replace(row, []),
      onRename: (row, text) => change(text, (parts) => replace(row, parts)),
      onMove: (row, before) => {
        const rest = items.filter((i) => !row.items.includes(i));
        rest.splice(before ? rest.indexOf(before.items[0]) : rest.length, 0, ...row.items);
        items = rest;
        show();
      },
    });
    const show = () => rows.render(
      groupItems(this._lang(), items, tileUnits(this._snap.quick_add)),
      {
        t: (key) => this._t(key), draggable: true,
        removeText: this._t("remove_label"),
      }
    );
    const replace = (row, parts) => {
      const at = items.indexOf(row.items[0]);
      items.splice(at, 1, ...parts);
      items = items.filter((i) => !row.items.includes(i));
      show();
    };
    // The backend reads the amounts; one text after the other, in order.
    let work = Promise.resolve();
    const change = (text, apply) => {
      work = work.then(async () => {
        let parts = [{ summary: text }]; // backend older than 3.9.0
        try {
          parts = (await this._send("split", { text })).items;
        } catch (e) {
          if ((e?.code || e?.error?.code) !== "unknown_command") {
            console.error("isl split failed", e);
          }
        }
        apply(parts.map(own));
      });
    };
    const add = (text) => change(text, (parts) => { items.push(...parts); show(); });
    wireAddLine(root, add);
    show();
    return async () => {
      const input = root.querySelector('[data-isl="input"]');
      if (input.value.trim()) add(input.value.trim());
      await work;
      return items.map((i) => i.summary);
    };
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
/*  away. The shop and AI sort are set up in the integration.          */
/* ------------------------------------------------------------------ */

const INTEGRATION_PATH = `/config/integrations/integration/${WS_DOMAIN}`;

const EDITOR_STYLES = `
  .isl-ed { display: flex; flex-direction: column; gap: 24px; }
  .isl-ed-hint { font-size: 0.85rem; color: var(--secondary-text-color); line-height: 1.4; }
  .isl-ed-warn { color: var(--warning-color); }
  .isl-ed-hint a { color: var(--primary-color); }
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

  _fTheme() {
    return this._fSelect("theme",
      THEME_CHOICES.map((c) => ({ value: c, label: this._t(`theme_${c}`) })));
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
  _defaults() { return LIST_DEFAULTS; }
  _cardType() { return TYPE_LIST; }
  _textDefaults() { return IntelligentShoppingListCard.prototype._textDefaults(); }

  setConfig(config) { super.setConfig(upToDate(config)); }

  _schema() {
    const list = this._lists?.find((l) => l.list_id === this._config.list_id);
    return [
      this._fList(),
      { ...this._fText("title"), default: listName(this._cardLang(), list?.name) },
      this._group("ed_sec_display", "mdi:eye-outline", [
        this._fTheme(),
        this._fSelect("display_order",
          DISPLAY_ORDERS.map((o) => ({ value: o, label: this._t(`order_${o}`) }))),
        this._fBool("show_count"),
        this._fBool("show_undo"),
        this._fBool("clear_completed"),
      ], true),
      this._group("ed_sec_texts", "mdi:format-text", [
        { ...this._fLanguage(), help: "ed_texts_help" },
        this._grid(
          this._fText("count_template"), this._fText("empty_list_text"),
          this._fText("add_placeholder"), this._fText("add_button_label"),
          this._fText("clear_completed_label"), this._fText("remove_label"),
          this._fText("ai_sort_label")),
      ]),
      this._group("ed_sec_icons", "mdi:palette-outline", [
        this._grid(
          this._fIcon("list_heading_icon"), this._fIcon("add_button_icon"),
          this._fIcon("undo_icon"), this._fIcon("ai_sort_icon")),
      ]),
    ];
  }

  _build() {
    super._build();
    const hint = document.createElement("div");
    hint.className = "isl-ed-hint";
    hint.innerHTML = `<span></span>
      <a href="${INTEGRATION_PATH}" target="_blank" rel="noreferrer"></a>`;
    this.querySelector(".isl-ed").append(hint);
    this._shopHint = hint;
  }

  _update() {
    super._update();
    if (!this._shopHint) return;
    this._shopHint.firstElementChild.textContent = this._t("ed_shop_about");
    this._shopHint.lastElementChild.textContent = this._t("ed_shop_open");
  }
}

/* --- tile-board editors (quick-add + recipes share one layout) --- */

class IslTileBoardEditor extends IslBaseEditor {
  _extraToggles() { return []; }

  _schema() {
    return [
      this._fList(),
      this._group("ed_sec_display", "mdi:eye-outline", [
        this._fTheme(),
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
