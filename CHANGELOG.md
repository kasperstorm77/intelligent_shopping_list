# Changelog

## 3.11.1

- **Repaired:** *Sort with AI* now and then changed nothing, because one of
  OpenRouter's providers sometimes answered that no item fits a category. It is
  now asked in a way that provider answers right, and once more if no item was
  placed. An instruction you have changed yourself still works.

## 3.11.0

- **Only the circle ticks an item.** A tap on the text now changes it, right
  there in the row. It used to tick the item too. The same in the basket, and a
  tap on an ingredient of a recipe changes that.
- **A ticked or removed item leaves the list at once**, without waiting for Home
  Assistant. If it can't be saved, it comes back. What stands above it stays in
  its place, also at the end of the page.
- **Repaired:** while a text was being changed, the first tap on another item
  only closed the text. Now that tap counts, and what was typed is saved.

## 3.10.2

- **Security:** a usual item or recipe could be saved with any text as its
  colour, and the card put that text into the page unchecked. Someone signed in
  to your Home Assistant could use this to run a script in the browser of
  everyone who opened the card. Home Assistant now only accepts the colours the
  card offers, and the card ignores any other, also one saved earlier or set as
  `default_color`.
- **Your own dashboard resources are left alone.** The integration used to
  remove every resource with the same file name as its cards. It now only
  touches its own, and shows a message under *Repairs* if there is another copy.

## 3.10.1

- **Repaired:** when you shortened a row of several items to what its first item
  already said, such as "3 l milk + milk" to "3 l milk", that item could no
  longer be ticked, changed or removed on the card, and the Family Sharing app
  stopped syncing the list. Items that are stuck this way work again after the
  update.

## 3.10.0

- **Themes.** Each card has a new option *Theme*, with the eight themes of the
  Family Sharing app: Clear, Sky, Lagoon, Meadow, Honey, Apricot, Berry and
  Plum, light or dark as Home Assistant. **The cards you already have become
  *Clear* after the update.** To get your dashboard's own colours back, choose
  *As Home Assistant* in the card's settings.
- **One size and one look for each kind of control**, on all three cards, in the
  menu and in the form: fields and buttons are 44 high, rows 48. Texts have
  three sizes, Home Assistant's own, so they follow your theme.
- The pencil and *Done* are round buttons like undo and AI sort, the menu of the
  three dots has icons, and "Show more" is a row like the others.
- The form of a usual item or recipe no longer has a *Remove* button; it is in
  the same menu that opens the form.

## 3.9.1

- **Ticked items are hidden by default.** This also applies to lists where you
  have never saved the list's settings. Turn on *Show ticked items* there (the
  cogwheel) to see them last on the list, under *In the basket*. Undo brings
  back an item ticked by mistake.
- **Ticked items are cleared every 5 days by default**, no longer every night.
  This also applies to lists where you have never saved the list's settings; a
  number you have saved stays. Change it under *Days between clearings*.
- The list settings now say "Show ticked items" and "Ticked items before “Show
  more”", because a ticked item may already be bought.

## 3.9.0

- **A simpler list card.** Tap an item to tick it off. The three dots open a
  menu to edit or remove it; the cross is gone, and a tap no longer starts
  editing. At the top are the list's name, the number of items with the shop,
  and round buttons for undo and AI sort. Everything is large enough to hit
  with a thumb.
- **"In the basket".** Checked-off items stand last under that heading, the
  latest first, with *Clear* beside it. After five of them comes *Show more*.
  Change the number, or hide them, in the list's settings (the cogwheel); that
  applies to every card with the list, and the card's own `hide_completed` is
  no longer used. The wide "Clear completed" button is gone, with its
  icon and colour options.
- **Undo brings back what you remove**: items, usual items and recipes, as they
  were and where they were. After removing a usual item or a recipe, a message
  offers it as well.
- **Quick add is now called "Usual items"**, and its tiles and the recipes are
  edited with the same handle and three dots. The card's type and options are
  unchanged. Titles, texts and icons you have set stay; an own heading above
  the items (`list_heading`) is now the name at the top.
- **Completed items are cleared automatically**, every night at 4. This is on
  by default, also for the lists you already have; the first time is the night
  after the update. Change the number of days between, or turn it off, in the
  list's settings (the cogwheel).
- **Name and amount are separate.** The list card shows the amount first,
  then the name, with what stood in brackets as small print
  below: `2 dl cream (cold)`. Both ends work: `2 bags nuts`, `bacon x 2`.
  Items are stored with `name`, `amount`, `amount_max`, `unit` and `note`
  beside `summary`, which stays exactly as you typed it.
- **Large amounts show in the larger unit**: 10 dl as 1 l, 1500 g as 1.5 kg.
- **Everything with the same name is one row with the total.** `5 dl milk` and
  `1 l milk` show as 1.5 l, wherever they came from. A quick-add tile or an
  item without an amount adds one: 1.5 l + 1×. Edit the row to change the
  total; ticking, removing or moving it applies to all of it, and undo takes
  off what was added last.
- **A quick-add tile says what one is.** Name a tile `1 l milk`, and every tap
  adds a litre; "milk" or "2× milk" typed on the list then counts in litres
  too. Tiles without an amount add one, as before.
- **The same look everywhere.** Tiles and ingredients show amount and name like
  the list does, and a recipe's ingredients are edited as rows: add, change,
  remove and drag them, or paste several lines at once.
- **Quick-add tiles and recipes can be put in order**: press the pencil and drag
  them by the handle, or use the arrow keys on it.
- **Shops and AI sort are set up once, for all dashboards**, in the settings of
  OpenRouter AI (the cogwheel): which shop a list is sorted for, the AI sort
  button, and the shops with their categories, which you add, rename, delete and
  drag into the order you walk through the shop. Cards that already have an AI
  sort button keep it until you choose a shop for their list there.
- AI sort asks about each name only once, also when it is on the list twice.
- **Apps can sync safely with a list** from several devices, also after being
  offline: see "Syncing with other devices" in the README.
  They can also add, rename and remove shops, and choose the shop of a list.
  The next version of the Family Sharing app uses this; the README also
  explains how to make a Home Assistant user for it.
- A list file that can't be read is no longer replaced by an empty list; a
  damaged one is kept as `….json.damaged`.
- An update from another device no longer empties a half-filled tile or recipe
  form, and Escape while renaming no longer saves the change.
- Recipes always add ingredients that have an amount. One without an amount is
  not added if the list already has it, with or without an amount.
- Sorting alphabetically and AI sort go by the name, without the amount.

## 3.8.1

- Everything you can see is now translated to Danish as well: the names in the
  card picker, the colour names, all error messages and the AI sort button.
- The card editors follow your own Home Assistant language, like the rest of
  the settings. The cards still use the list's or the card's language.
- The OpenRouter AI settings say so at once if the saved model no longer
  exists.

## 3.8.0

- **OpenRouter AI is now an entry of its own**, next to your lists, instead of
  a page inside every list's options. Existing settings are moved over
  automatically; the lists and cards are unchanged.
- **New card editors** built on Home Assistant's own form: the list and what
  it shows first, texts and icons folded away, and AI sort in its own box.
  Existing card configurations keep working as they are.
- A newly added card starts on your first list.
- Deleting the last list removes the cards from the dashboard resources.
- Needs Home Assistant 2026.11 or newer.
