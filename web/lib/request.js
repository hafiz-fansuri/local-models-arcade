const modes = new Set(['chat', 'coding', 'note', 'file']);

export function parseRequest(body) {
  if (!body || !modes.has(body.mode) || typeof body.prompt !== 'string' ||
      !body.prompt.trim() || body.prompt.length > 4500) {
    throw new Error('Choose an action and enter a message up to 4,500 characters.');
  }
  const text = body.attachmentText ?? '';
  const image = body.image ?? '';
  if (typeof text !== 'string' || text.length > 4000 || typeof image !== 'string' ||
      image.length > 1350000 || (image && !/^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}$/.test(image))) {
    throw new Error('Attach a supported image under 1 MB or a text excerpt up to 4,000 characters.');
  }
  const suggested = typeof body.filename === 'string' ? body.filename.trim() : '';
  if (suggested && !/^[a-z0-9][a-z0-9 ._-]{0,77}\.[a-z0-9]{1,8}$/i.test(suggested)) {
    throw new Error('Use a simple download filename such as notes.md or example.py.');
  }
  const filename = body.mode === 'note' ? (suggested || 'draft.md') :
    body.mode === 'file' ? (suggested || 'draft.txt') : null;
  if (body.mode === 'note' && !filename.toLowerCase().endsWith('.md')) {
    throw new Error('Obsidian note downloads must end in .md.');
  }
  return { mode: body.mode, prompt: body.prompt.trim(), text, image, filename };
}
