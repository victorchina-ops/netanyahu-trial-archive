// Used by the downloadable edition. Classic scripts can load sibling files when
// a reader opens index.html directly; fetch() on those files is browser-dependent.
(() => {
  const pending = new Map();

  function load(key, path) {
    if (pending.has(key)) return pending.get(key).promise;

    const script = document.createElement("script");
    const request = {};
    request.promise = new Promise((resolve, reject) => {
      request.resolve = resolve;
      request.reject = reject;
    });
    pending.set(key, request);

    script.onload = () => {
      script.remove();
      pending.delete(key);
      if (!request.received) request.reject(new Error("קובץ הנתונים אינו תקין."));
    };
    script.onerror = () => {
      script.remove();
      pending.delete(key);
      request.reject(new Error("קובץ הנתונים חסר. יש לחלץ את כל תוכן קובץ ה־ZIP ולפתוח שוב את האתר."));
    };
    script.src = path;
    document.head.append(script);
    return request.promise;
  }

  window.ARCHIVE_LOCAL_DATA = {
    json(name) {
      return load(name, "./data/" + encodeURIComponent(name) + ".js");
    },
    text(docId) {
      return load("texts/" + docId, "./data/texts/" + encodeURIComponent(docId) + ".js");
    },
    receive(key, value) {
      const request = pending.get(key);
      if (request) {
        request.received = true;
        request.resolve(value);
      }
    },
  };
})();
