// Right-click a selected word on any page -> open the calculator with it.
// Promise-style calls work in every browser that runs this (Chrome/Edge MV3, Firefox, Safari).
const api = globalThis.browser || globalThis.chrome;

async function addMenu() {
  if (!api.contextMenus) return;               // Safari on iPhone/iPad and Firefox on Android have no menus
  try {
    await api.contextMenus.removeAll();
    api.contextMenus.create({ id: "btf-calc", title: api.i18n.getMessage("menuTitle"), contexts: ["selection"] });
  } catch (e) { /* menus are a convenience; the popup works without them */ }
}
api.runtime.onInstalled.addListener(addMenu);
if (api.runtime.onStartup) api.runtime.onStartup.addListener(addMenu);

if (api.contextMenus) {
  api.contextMenus.onClicked.addListener(async (info) => {
    if (info.menuItemId !== "btf-calc") return;
    const text = String(info.selectionText || "").slice(0, 120);
    await api.storage.local.set({ pending: { text, at: Date.now() } });
    try {
      await api.action.openPopup();            // Chrome 127+, Edge, Firefox 127+, Safari 17+
    } catch (e) {                               // older browsers: open the calculator in a tab
      api.tabs.create({ url: api.runtime.getURL("popup.html?tab=1#" + encodeURIComponent(text)) });
    }
  });
}
