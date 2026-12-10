// Right-click a selected word on any page -> open the calculator with it.
const api = globalThis.browser || globalThis.chrome;

function addMenu() {
  api.contextMenus.removeAll(() => {
    api.contextMenus.create({ id: "btf-calc", title: api.i18n.getMessage("menuTitle"), contexts: ["selection"] });
  });
}
api.runtime.onInstalled.addListener(addMenu);
if (api.runtime.onStartup) api.runtime.onStartup.addListener(addMenu);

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
