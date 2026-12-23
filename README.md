# Intelligent Shopping List

Shared shopping lists for Home Assistant, with one-tap quick-add tiles,
recipes and undo. Everything syncs live between dashboards and phones, and
optional AI sorting puts the list in the order you walk through the shop.

<a href="https://buymeacoffee.com/kstorm77"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="45"></a>

![The list card with undo and AI sort, the quick-add tiles and the recipes](https://raw.githubusercontent.com/kasperstorm77/intelligent_shopping_list/main/images/cards.png)

- **Lists**: as many as you like. Drag to reorder, rename in place, clear
  what's done.
- **Quick-add tiles**: one tap adds an item, another makes it `2× Milk`.
- **Recipes**: add all the ingredients at once, skipping what's already on
  the list.
- **Undo**: takes back the last check-offs, renames, quick-adds and recipe
  adds.
- **AI sort** (optional): groups items by shop section through
  [OpenRouter](https://openrouter.ai), with your own API key.
- **Cards included**: three dashboard cards in English and Danish, all set
  up in the visual editor.

The lists are stored locally and are separate from Home Assistant's own
to-do lists.

<!-- ha-marketplace:exclude-start -->
## Installation

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=kasperstorm77&repository=intelligent_shopping_list&category=integration)

Or by hand: **Settings → Marketplace → Add from link**, enter
`kasperstorm77/intelligent_shopping_list` and install it. Without the
Marketplace, copy `custom_components/intelligent_shopping_list` into your
`config/custom_components/` folder and restart Home Assistant.

Needs Home Assistant 2026.11 or newer.
<!-- ha-marketplace:exclude-end -->

The cards are bundled with the integration and served by it. With the
default options, they are added to your dashboard resources automatically,
so there is nothing to install for them.

## Setup

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=intelligent_shopping_list)

Settings → Devices & services → **Add integration** → *Intelligent
Shopping List*, then choose what to add:

- **Shopping list**: as many as you like. Each is an entry of its own.
- **OpenRouter AI**: optional, at most one. Only needed for the AI sort
  button, and shared by all lists.

The two are separate: a list holds no AI settings and works without them,
and deleting OpenRouter AI leaves the lists as they are.

### Shopping list

Give the list a name and choose the cards' language. The name, without
special characters, becomes the **list ID** (`Weekly shop` →
`weekly_shop`) that the cards point to. The list's settings (the cogwheel):

| Option | Default | |
| --- | --- | --- |
| Card language | Automatic | `Automatic` uses each viewer's Home Assistant language (English is the fallback). `Dansk` or `English` sets it for everyone. A card can override it. |
| Undo history | 10 | How many actions the undo button can revert (1–50). Kept in memory; a restart clears it. |
| Auto-register the Lovelace card resource | on | Turn off if you manage dashboard resources yourself; then add `/intelligent_shopping_list_static/intelligent-shopping-list.js` as a JavaScript module. |

### OpenRouter AI (optional)

| Field | |
| --- | --- |
| API key | Your OpenRouter key. It is checked when you change it. In the settings, leave the field empty to keep the saved key; the key is never sent back to the browser. |
| Model | Suggestions are loaded from OpenRouter's catalogue, or type any OpenRouter model ID. It is checked against the catalogue when you save. |
| Keys and groups | One entry per key: `Key\|value, value, value`, e.g. `Supermarket\|Fruit & vegetables, Bread & bakery, Dairy & eggs, Frozen food`. The values are the groups, in the order the list should follow. |
| Instruction | The system prompt. `{key}` is replaced by the key chosen on the card, and `{values}` by that key's values, comma-separated. Leave it empty to restore the default. |

## Cards

All three cards have a visual editor; no YAML is needed. The list and what
it shows come first, texts and icons are folded away, and everything about
AI sort sits in a box of its own. Every text option falls back to a
translated default when left empty.

### `custom:intelligent-shopping-list`, the list

```yaml
type: custom:intelligent-shopping-list
list_id: weekly_shop
```

| Option | Default | |
| --- | --- | --- |
| `list_id` | — | **Required.** The list to show. |
| `title` | none | Card title. |
| `language` | `auto` | `auto`, `da` or `en`. `auto` follows the list's language, then the viewer's Home Assistant language. |
| `hide_completed` | `true` | Hide checked-off items. |
| `display_order` | `manual` | `manual` (drag to reorder), `none` (stored order), `alpha_asc`, `alpha_desc`. |
| `show_count` | `true` | Show the counter line. |
| `count_template` | translated | Counter text; `{count}` is the number of open items, `**bold**` is supported. |
| `list_heading`, `list_heading_icon` | translated, `mdi:format-list-checks` | Heading above the items. |
| `add_placeholder`, `add_button_label`, `add_button_icon` | translated, `mdi:plus` | The add field. |
| `remove_label`, `remove_icon` | translated, `mdi:close` | The per-item remove button. |
| `empty_list_text` | translated | Shown when the list is empty. |
| `clear_completed` | `true` | Show the *clear completed* button. |
| `clear_completed_label`, `clear_completed_icon`, `clear_completed_color` | translated, `mdi:broom`, `orange` | Its text, icon and colour (any HA colour name). |
| `show_undo`, `undo_icon` | `true`, `mdi:undo` | The undo button (top-right). |
| `ai_sort` | `false` | Show the AI sort button (top-right). Needs OpenRouter AI. |
| `ai_sort_key` | — | Which key's groups to sort by (from the OpenRouter AI settings). |
| `ai_sort_label`, `ai_sort_icon` | translated, `mdi:creation` | The button shows `<label> - <key>`. |

### `custom:intelligent-shopping-list-quick-add`, quick-add tiles

Tapping a tile adds the item, or bumps its count if it's already on the
list. The pencil button switches to edit mode, where you add, edit and
remove tiles. Tiles are stored in the list and shared by every card that
shows it.

| Option | Default | |
| --- | --- | --- |
| `list_id` | — | **Required.** |
| `language` | `auto` | As above. |
| `heading`, `heading_icon` | translated, `mdi:flash` | |
| `columns` | `3` | 1–6. |
| `default_icon`, `default_color` | `mdi:basket-plus`, `primary` | For tiles without their own. |
| `empty_text` | translated | |
| `allow_edit` | `true` | Show the pencil button. |

### `custom:intelligent-shopping-list-recipes`, recipes

Tapping a recipe adds all its ingredients. Recipes are managed in edit mode,
the same way as quick-add tiles.

Same options as quick-add (`columns` defaults to `2`, `heading_icon` to
`mdi:chef-hat`, `default_icon` to `mdi:silverware-fork-knife`), plus
`skip_duplicates` (default `true`): ingredients already on the list are not
added again.

## Undo

The undo button reverts the newest recorded action on the list, one action
per press:

| Action | Undo |
| --- | --- |
| Item checked / unchecked | Restores the previous status. |
| Item renamed | Restores the old name (one step per committed rename). |
| Quick-add tile tapped | Removes the new item, or steps the count back (`3× Milk` → `2× Milk`). |
| Recipe added | Removes exactly the items that add created. |

The history belongs to the list, not the card, so a quick-add or recipe
tapped on its own card can be undone from the list card, on any device.
Typing an item in, removing, dragging, clearing completed and AI sort are
not recorded.

## AI sort

With `ai_sort: true` and a key chosen, the list card shows **AI sort -
\<key\>**. Pressing it:

1. sends only the open items, as `{id, name}` (count prefixes stripped), to
   the configured model, with the instruction and the key's groups;
2. asks for a strict JSON answer of `{id, group}` pairs. The answer never
   contains item names, so the model can't rename, drop or invent items;
3. stable-sorts the open items by their group's position. Items the model
   marks `null`, leaves out, or puts in an unknown group go last, in their
   original order. Completed items keep their places;
4. checks that the result holds exactly the same items before saving.
   Otherwise, and on any API error, the list is left untouched.

Items added while the model is working are kept and count as unmatched. The
new order is the list's stored order, so it shows with `display_order`
`manual` or `none`.

## Languages

Card texts come from a built-in dictionary (`da`, `en`) in
`lovelace/intelligent-shopping-list.js`. Precedence: the card's `language`,
then the list's *Card language* option, then the viewer's Home Assistant
language, then English. The card editors follow the viewer's Home Assistant
language, and so do the settings dialogs, which use Home Assistant's own
translations (`translations/en.json`, `da.json`). To add a language, add an
`I18N` block, a `translations/<lang>.json` file and the code to `LANGUAGES`
in both `const.py` and the card.

## Data and privacy

- Each list: `.storage/intelligent_shopping_list.<list_id>.json` (part of
  Home Assistant backups).
- OpenRouter settings, including the API key: in the OpenRouter AI config
  entry, like the credentials of any other integration.
- Only OpenRouter AI talks to the internet: AI sort sends the open item
  names to OpenRouter, and its settings dialog reads OpenRouter's public
  model list. Without it, nothing leaves your Home Assistant.
- Diagnostics (⋮ → *Download diagnostics*) are per entry: counts and
  settings only for a list, with no item names; OpenRouter AI has the API key
  redacted.

## Removing

Delete the lists and OpenRouter AI under Settings → Devices & services, then
uninstall the integration. Deleting a list deletes its items, tiles and
recipes; deleting the last one also removes the cards from the dashboard
resources.

## WebSocket API

All list commands take `{type, list_id, …}`; the cards use nothing else.

| Command | Purpose |
| --- | --- |
| `intelligent_shopping_list/lists` | Lists with `name`, `language` and open `count`. |
| `intelligent_shopping_list/subscribe` | Streams `{items, quick_add, recipes, undo, language}` snapshots. |
| `intelligent_shopping_list/add` | Add one item. |
| `intelligent_shopping_list/add_or_increment` | Quick-add: add, or bump the count prefix. |
| `intelligent_shopping_list/add_many` | Add many (`skip_duplicates`; `label` names it in the undo history). |
| `intelligent_shopping_list/update` | Change an item's `summary` and/or `status`. |
| `intelligent_shopping_list/remove` | Remove an item. |
| `intelligent_shopping_list/move` | Move `uid` before `before_uid` (`null` = end). |
| `intelligent_shopping_list/clear_completed` | Remove all completed items. |
| `intelligent_shopping_list/undo` | Revert the newest recorded action: `{undone, applied}`. |
| `intelligent_shopping_list/ai_sort` | AI-sort the open items by `key`: `{sorted, matched, unmatched}`. |
| `intelligent_shopping_list/ai/config` | `{configured, model, keys, groups}`, never the API key. |
| `intelligent_shopping_list/quick_add/{create,update,remove}` | Quick-add tile CRUD. |
| `intelligent_shopping_list/recipe/{create,update,remove}` | Recipe CRUD. |

## Development

```
custom_components/intelligent_shopping_list/
├── __init__.py          # list manager, undo, WebSocket API, card serving, migration
├── ai.py                # OpenRouter settings + AI sort (classify → deterministic reorder)
├── brand/               # icon
├── config_flow.py       # the two kinds of entry: shopping list, OpenRouter AI
├── const.py             # options, defaults, default AI instruction
├── diagnostics.py
├── store.py             # JSON store per list
├── manifest.json
├── translations/        # en, da
└── lovelace/intelligent-shopping-list.js   # all three cards + editors + I18N
```

Run the tests with `pip install -r requirements_test.txt` and `pytest`. Before
a release, start the *Validate* workflow by hand: it runs the HACS and hassfest
checks the Marketplace asks for.

## License

MIT, see [LICENSE](LICENSE).
