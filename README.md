# Intelligent Shopping List

Shared shopping lists for Home Assistant, with one-tap tiles for usual items,
recipes and undo. Everything syncs live between dashboards and phones, and
optional AI sorting puts the list in the order you walk through the shop.

<a href="https://buymeacoffee.com/kstorm77"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="45"></a>

![The list card with undo and AI sort, the usual items and the recipes](https://raw.githubusercontent.com/kasperstorm77/intelligent_shopping_list/main/images/cards.png)

- **Lists**: as many as you like. Tap the circle when an item is in the basket,
  drag to reorder, and clear the basket, or let it clear itself every few days.
- **Amounts add up**: `5 dl milk` and `1 l milk` are one row,
  1.5 l milk. Edit it to change the total. Large amounts
  show in litres or kilos.
- **Usual items**: tiles where one tap adds an item, another adds one more.
- **Recipes**: add all the ingredients at once, skipping what's already on
  the list.
- **Undo**: takes back the last check-offs, edits, removals and what tiles
  and recipes added.
- **AI sort** (optional): puts items in the order of the shop through
  [OpenRouter](https://openrouter.ai), with your own API key.
- **Cards included**: three dashboard cards in English and Danish, all set
  up in the visual editor.
- **Phone app** (optional): [Family Sharing](#family-sharing-app) can use the
  same lists. Everything else here works without it.

The lists are stored locally and are separate from Home Assistant's own
to-do lists.

<!-- ha-marketplace:exclude-start -->
## Installation

You can install it today, in one of two ways. Both give you the same integration.

**With the Marketplace** (HACS, built into Home Assistant): the easy way, and
Home Assistant tells you when there is an update.

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=kasperstorm77&repository=intelligent_shopping_list&category=integration)

1. Select the button above, or go to **Settings → Marketplace** and search for
   *Intelligent Shopping List*.
2. Install it and restart Home Assistant.

**By hand**, without the Marketplace:

1. Download *Source code (zip)* from the
   [latest release](https://github.com/kasperstorm77/intelligent_shopping_list/releases/latest)
   and unpack it.
2. Copy the folder `custom_components/intelligent_shopping_list` into the
   `custom_components` folder of your Home Assistant configuration. Make that
   folder if it isn't there.
3. Restart Home Assistant. To update later, do the same with the new release.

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
| Show ticked items | off | When on, ticked items stand last on the list, under *In the basket*, the latest first. |
| Ticked items before “Show more” | 5 | The rest unfold with a tap (1–100). |
| Undo history | 10 | How many actions the undo button can revert (1–50). Kept in memory; a restart clears it. |
| Clear completed items automatically | on | Removes everything that is checked off, at 4 in the morning. The first time is after the number of days below. |
| Days between clearings | 5 | 1 clears every night, 7 once a week (1–365). |
| Auto-register the Lovelace card resource | on | Turn off if you manage dashboard resources yourself; then add `/intelligent_shopping_list_static/intelligent-shopping-list.js` as a JavaScript module. |

### OpenRouter AI (optional)

| Field | |
| --- | --- |
| API key | Your OpenRouter key. It is checked when you change it. In the settings, leave the field empty to keep the saved key; the key is never sent back to the browser. |
| Model | Suggestions are loaded from OpenRouter's catalogue, or type any OpenRouter model ID. It is checked against the catalogue when you save. |
| Instruction | The system prompt. `{key}` is replaced by the shop, and `{values}` by its categories, comma-separated. Leave it empty to restore the default. |

Its settings (the cogwheel) open a menu. What you set there applies to every
card on every dashboard:

| Choice | |
| --- | --- |
| Choose a list's shop and AI sort | The shop the list is sorted for, and whether its cards show the **Sort with AI** button. |
| Edit a shop and its categories | Add, rename, delete and drag the categories, or rename or delete the shop. |
| Add a shop | A name and its categories, in the order you walk through it. A new installation has an example, "Supermarket". |
| API key, model and instruction | The fields above. |

## Cards

All three cards have a visual editor; no YAML is needed. The list and what
it shows come first; texts and icons are folded away. The shop and AI sort are
set up in [OpenRouter AI](#openrouter-ai-optional), not on the card. Every
text option falls back to a translated default when left empty.

### `custom:intelligent-shopping-list`, the list

```yaml
type: custom:intelligent-shopping-list
list_id: weekly_shop
```

Tap the circle to tick an item off; it leaves the list at once. Undo brings it
back, and so does its circle under *In the basket*, if that is shown. Tap the
text to change it, such as "3 cucumbers" to "4 cucumbers": Enter saves, Escape
leaves it as it was. The three dots open a menu to edit or remove the item, and
the handle moves it. The buttons at the top are undo and, if it is [set
up](#openrouter-ai-optional), AI sort.

| Option | Default | |
| --- | --- | --- |
| `list_id` | — | **Required.** The list to show. |
| `theme` | `clear` | The card's colours, light or dark as Home Assistant: `clear`, `sky`, `lagoon`, `meadow`, `honey`, `apricot`, `berry`, `plum`, or `home_assistant` for those of your own theme. |
| `title` | the list's name | The name at the top. |
| `language` | `auto` | `auto`, `da` or `en`. `auto` follows the list's language, then the viewer's Home Assistant language. |
| `display_order` | `manual` | `manual` (drag to reorder), `none` (stored order), `alpha_asc`, `alpha_desc`. |
| `show_count` | `true` | Show the number of items below the name. |
| `count_template` | "6 items · Supermarket" | Your own text instead of the number and the shop; `{count}` is the number of open items, counting each name once; `**bold**` is supported. |
| `list_heading_icon` | none | An icon by the name. |
| `add_placeholder`, `add_button_label`, `add_button_icon` | translated, `mdi:plus` | The add field. |
| `remove_label` | translated | *Remove* in an item's menu. |
| `empty_list_text` | translated | Shown when the list is empty. |
| `clear_completed` | `true` | Show *Clear* by *In the basket*. |
| `clear_completed_label` | translated | Its text. |
| `show_undo`, `undo_icon` | `true`, `mdi:undo` | The undo button. |
| `ai_sort_label`, `ai_sort_icon` | translated, `mdi:creation` | The AI sort button; the label is its tooltip. |

### `custom:intelligent-shopping-list-quick-add`, usual items

Tapping a tile adds the item, or adds to it if it's already on the list. Name
a tile with an amount, such as `1 l milk`, to say what one is: each tap adds a
litre, and "milk" typed on the list counts as one too. The pencil button switches to edit mode, where you add
tiles, drag them by the handle, and edit or remove them with the three dots. Tiles are stored in the list and shared by every card that
shows it.

| Option | Default | |
| --- | --- | --- |
| `list_id` | — | **Required.** |
| `language` | `auto` | As above. |
| `theme` | `clear` | As above. |
| `heading`, `heading_icon` | translated, `mdi:pin` | |
| `columns` | `3` | 1–6. |
| `default_icon`, `default_color` | `mdi:basket-plus`, `primary` | For tiles without their own. |
| `empty_text` | translated | |
| `allow_edit` | `true` | Show the pencil button. |

### `custom:intelligent-shopping-list-recipes`, recipes

Tapping a recipe adds all its ingredients. Recipes are managed in edit mode,
the same way as the usual items.

Same options as quick-add (`columns` defaults to `2`, `heading_icon` to
`mdi:chef-hat`, `default_icon` to `mdi:silverware-fork-knife`), plus
`skip_duplicates` (default `true`): ingredients already on the list are not
added again, unless they have an amount; amounts are added up.

## Undo

The undo button reverts the newest recorded action on the list, one action
per press:

| Action | Undo |
| --- | --- |
| Item checked / unchecked | Restores the previous status, for a total of all that was added up. |
| Item renamed | Restores the old name (one step per committed rename). |
| Quick-add tile tapped | Removes the new item, or steps the count back (`3× Milk` → `2× Milk`). |
| Recipe added | Removes exactly the items that add created. |
| Item, usual item or recipe removed | Puts it back as it was, in its old place. |

The history belongs to the list, not the card, so a quick-add or recipe
tapped on its own card can be undone from the list card, on any device.
After removing a usual item or a recipe, a message with *Undo* shows as well.
Typing an item in, dragging, clearing completed and AI sort are not recorded.

## Shops

A shop is a name and its categories, in the order you walk through it. Choose the
shop of a list in the settings of [OpenRouter AI](#openrouter-ai-optional).
**AI sort** then puts the items in that order: vegetables first, frozen food
last, or whatever your shop looks like. The list stays one plain list, and you
can drag the items as you like afterwards.

Shops are edited under *Edit a shop and its categories* in the same settings.
Changes count for all lists and dashboards at once.

## AI sort

With a shop chosen for the list and the button turned on in the settings of
OpenRouter AI, the list card shows **Sort with AI**. Pressing it:

1. sends only the open items, as `{id, name}` (amounts stripped), to the
   configured model, with the instruction and the shop's categories. Items that an
   app has put in one are left out;
2. asks for a strict JSON answer of `{id, group}` pairs. The answer never
   contains item names, so the model can't rename, drop or invent items;
3. stable-sorts the open items by their group's position. Items the model
   marks `none`, leaves out, or puts in an unknown group go last, in their
   original order. Completed items keep their places;
4. checks that the result holds exactly the same items before saving.
   Otherwise, and on any API error, the list is left untouched.

Items added while the model is working are kept and count as unmatched. The
new order is the list's stored order, so it shows with `display_order`
`manual` or `none`.

Cards from before 3.9.0 have the shop and the button in their own options,
`ai_sort_key` and `ai_sort`. They keep working until you choose a shop for the
list in the settings; from then on, the settings decide.

## Languages

Card texts come from a built-in dictionary (`da`, `en`) in
`lovelace/intelligent-shopping-list.js`. Precedence: the card's `language`,
then the list's *Card language* option, then the viewer's Home Assistant
language, then English. The card editors follow the viewer's Home Assistant
language, and so do the settings dialogs, which use Home Assistant's own
translations (`translations/en.json`, `da.json`). To add a language, add an
`I18N` block, a `translations/<lang>.json` file and the code to `LANGUAGES`
in both `const.py` and the card.

## Family Sharing app

*Family Sharing* is a phone app that can use your lists, so that a family can
shop from their phones, also without a connection: changes sync when the phone
is back. You need version 1.9.0 or newer of the app:

- **iPhone and iPad** (iOS 15 or newer): [Family Sharing in the App Store](https://apps.apple.com/app/id6762506598).
  It needs a subscription after 7 free days, one for the whole family. It is not
  available in France or mainland China.
- **Android** (7.0 or newer): in a free test that anyone can join. Use the
  Google account on your phone:
  1. [Join the tester group](https://groups.google.com/g/family-sharing-testers).
     You are a member at once.
  2. [Accept the test](https://play.google.com/apps/testing/dk.stormstyrken.familysharing).
  3. [Install Family Sharing](https://play.google.com/store/apps/details?id=dk.stormstyrken.familysharing)
     from Google Play. The page only opens for testers, and a search doesn't find it.

  It can take some hours before Google lets a new member in, and the test is not
  available in France. The developer can see the members' mail addresses; other
  members can't. [More about the test](https://storm-ish.dk/family-sharing/privacy.html#android-test).

[More about the app and Home Assistant](https://storm-ish.dk/family-sharing/#home-assistant).

The app is optional: the lists and cards work fully without it, and the app works without
Home Assistant. Connected, they share the items, the shops with their
categories, and which shop a list is sorted for. Changes go both ways.

[Family sharing relay](https://github.com/kasperstorm77/family_sharing_relay)
is another optional integration for the app: it keeps encrypted packets for
phones that are not online at the same time. The app and the two integrations
are separate and don't need each other. Each works fully by itself, and
together they cover both the lists and the rest of what the family shares.

### A Home Assistant user for the app (optional)

The app signs in to Home Assistant once, and the family's devices share
that sign-in. It is the same one for the lists and, if you have it, for Family
sharing relay. You can use a user you already have, but one just for the app is
better: it needs no administrator rights, and you can remove it without locking
anyone out.

1. Go to **Settings → People**, open the **Users** tab and select
   **Add user**. (A user, not a person: then the app doesn't show up as a member
   of the household.)
2. Give it a display name such as `Family Sharing`, a username and a password
   that you don't use anywhere else.
3. Leave **Administrator** off.
4. Leave **Local access only** off if the phones should also sync away from
   home. That needs a Home Assistant you can reach from outside. With it on,
   they only sync on your home network.
5. Select **Create**, and use this username and password when the app asks you
   to sign in.

Good to know:

- Home Assistant can't limit a user to the shopping lists. Whoever has this
  sign-in can also see and control your devices, so only share it with people
  you trust with that.
- If a phone is lost, delete the user under **Users**. That signs out all the
  devices at once. Then make a new user and sign in again. If the app uses your
  own account, delete the app's sign-in on your profile page instead, under
  **Security**.

## Data and privacy

- Each list: `.storage/intelligent_shopping_list.<list_id>.json` (part of
  Home Assistant backups).
- OpenRouter settings, including the API key: in the OpenRouter AI config
  entry, like the credentials of any other integration.
- Only OpenRouter AI talks to the internet: AI sort sends the open item
  names to OpenRouter, and its settings dialog reads OpenRouter's public
  model list. Without it, nothing leaves your Home Assistant,
  unless you sign in with an app that uses the lists.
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
| `intelligent_shopping_list/subscribe` | Streams `{items, quick_add, recipes, undo, name, language, sections, shops_rev, shops_renamed, shops_removed, shops_removed_from, shop_setup}` snapshots. `sections` is every shop with its sections in order, `{shop: [section]}`; `shop_setup` is `{shop, ai_sort}` for this list (`shop` is empty for none), or `null` if it was never set up. |
| `intelligent_shopping_list/add` | Add one item. |
| `intelligent_shopping_list/add_or_increment` | Quick-add: add, or bump the count prefix. |
| `intelligent_shopping_list/add_many` | Add many (`skip_duplicates`; `label` names it in the undo history). |
| `intelligent_shopping_list/update` | Change an item's `summary` and/or `status`. |
| `intelligent_shopping_list/update_many` | Set `status` for `uids`, as one undo step (`label` names it there). |
| `intelligent_shopping_list/replace` | Give the items `uids`, shown as one row, a new `summary`. |
| `intelligent_shopping_list/split` | How a line `text` is read: `{items: [{summary, name, amount?, amount_max?, unit?, note?}]}`. Saves nothing. |
| `intelligent_shopping_list/remove` | Remove an item, or a list of `uid`s as one undo step (`label` names it there). This and the two `remove` calls below answer with an `undo_id`. |
| `intelligent_shopping_list/move` | Move `uid` (one or a list) before `before_uid` (`null` = end, its own uid = stay). |
| `intelligent_shopping_list/sections/update` | Set all `sections` of the shop `key`, in order. `renamed` is accepted and has no effect. Takes no `list_id`. |
| `intelligent_shopping_list/clear_completed` | Remove all completed items. |
| `intelligent_shopping_list/undo` | Revert the newest recorded action, or the one with `undo_id`: `{undone, applied}`. |
| `intelligent_shopping_list/shop/add` | Add the shop `name` with its `sections` (at least one): `{key, sections}`. A shop with this name, in any case, is returned as it is. |
| `intelligent_shopping_list/shop/rename` | Rename the shop `key` to `name`: `{key}`. Lists and items follow. |
| `intelligent_shopping_list/shop/remove` | Remove the shop `key`. Its lists are left without a shop. |
| `intelligent_shopping_list/shop_setup/update` | Choose the `shop` of a list (empty for none), optionally with `ai_sort`; answers with the list's `shop_setup`. |
| `intelligent_shopping_list/ai_sort` | AI-sort the open items by `key`: `{sorted, matched, unmatched}`. |
| `intelligent_shopping_list/ai/config` | `{configured, model, keys, groups}`, never the API key. |
| `intelligent_shopping_list/quick_add/{create,update,remove,move}` | Quick-add tiles; `move` as for items. |
| `intelligent_shopping_list/recipe/{create,update,remove,move}` | Recipes; `move` as for items. |

### Syncing with other devices

For apps that keep a copy of a list and may be offline or lose an answer:

- **`rev`**, a number that only grows: on an item, when its `summary` or
  `status` last changed; on the snapshot, for every change and every load of
  the list. `add`, `add_or_increment`, `update` and `remove` answer with it.
- **`add` with `uid`** (made by you, 1–64 characters) can be repeated: if the
  item is there, you get it as it is; if it was removed since, the error is
  `removed`.
- **`update` and `remove` with `if_rev`** do nothing if the item has another
  `rev` by then; the error is `changed`.
- **The order** is the order of `items`. `move` changes it, and so does AI sort:
  the list's `rev` grows then, but the items keep theirs.
- **`subscribe` with `since`** (a `rev`; 0 for all) adds `removed`, `{uid: {rev,
  done}}`, to the snapshots: what was removed after it, and whether it was
  checked off. This is kept for 90 days, at most 1000 items. If `removed_from`
  is newer than the last `rev` you saw, some of it is missing.

The shops, their categories (`sections`) and the list's `shop_setup` are part of every
snapshot, so a copy of them stays up to date in the same way. A shop's `key` is
its name. After a rename, `shops_renamed` leads from every earlier name to the
one it has now, until another shop gets that name. The `shop/…` and
`shop_setup/update` calls can be repeated: the second time changes nothing.
They answer `not_configured` without OpenRouter AI, where the shops are kept.

- **`shops_rev`** is one number for all lists. It grows with every change of a
  shop: its name, its sections or their order. It is `null` when there are no
  shops here because OpenRouter AI isn't set up, or isn't loaded yet while Home
  Assistant starts; that does not mean the shops were deleted.
- **`shops_removed`**, `{name: shops_rev}`, is the shops that were deleted here
  on purpose, also under the names they had before, until a shop gets that name
  again. Only delete your copy of a shop if it is in here with a number greater
  than the last `shops_rev` you saw. A shop that is just missing was not
  deleted: the settings may be new or restored from a backup, and `shops_rev`
  can then be lower than before. `shops_removed_from` is the `shops_rev` from
  which the list is complete; it holds the latest 100.
- **`sections/update`, `shop/rename` and `shop/remove` with `if_rev`** (a
  `shops_rev`) do nothing if a shop was changed since; the error is `changed`.
  They and `shop/add` answer with the new `shops_rev`.

OpenRouter's key, model and instruction are never sent.

Look for `rev` in a snapshot first: versions before 3.9.0 refuse these keys.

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
