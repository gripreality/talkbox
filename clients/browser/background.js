chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => chrome.contextMenus.create({
    id:'read',title:'Read with LanReader',contexts:['selection']
  }));
});
async function show(text) {
  const {readerWindow} = await chrome.storage.session.get('readerWindow');
  if (text) await chrome.storage.session.set({passage:text});
  if (readerWindow) {
    try {
      await chrome.windows.update(readerWindow,{focused:true});
      return;
    } catch (_) { /* Closed while the extension was asleep. */ }
  }
  const w = await chrome.windows.create({url:chrome.runtime.getURL('index.html'),
    type:'popup',width:490,height:740});
  await chrome.storage.session.set({readerWindow:w.id});
}
chrome.contextMenus.onClicked.addListener(info => {
  if (info.menuItemId === 'read' && info.selectionText) show(info.selectionText);
});
chrome.action.onClicked.addListener(() => show());
chrome.windows.onRemoved.addListener(async id => {
  if ((await chrome.storage.session.get('readerWindow')).readerWindow === id)
    await chrome.storage.session.remove('readerWindow');
});
