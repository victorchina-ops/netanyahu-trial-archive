/**
 * Display-layer normalizer for extracted court PDF texts.
 * Repairs un-mirrored RTL brackets () / [], Net-HaMishpat wrap glitches, stray PUA/NUL controls,
 * and word-per-line PDF punctuation collisions without altering canonical archive text files.
 */
(function () {
  "use strict";

  const HEBREW_OR_ALNUM_RX = /^[A-Za-z0-9\u05D0-\u05EA]$/;

  function isWordChar(ch) {
    return Boolean(ch && HEBREW_OR_ALNUM_RX.test(ch));
  }

  /**
   * Two-stack bracket resolver for '()', '[]', and '{}'.
   * Repairs visual RTL inverted pairs like ')מיסוי וכלכלה(' -> '(מיסוי וכלכלה)' and '] נוסח חדש [' -> '[נוסח חדש]'
   * while preserving legitimate single-sided list markers such as '1) ' or 'א) '.
   */
  function repairBrackets(str) {
    if (!str || !/[()[\]{}]/.test(str)) return str;
    const chars = Array.from(str);
    const pairs = [
      ["(", ")", true],
      ["[", "]", false],
      ["{", "}", false],
    ];

    for (const [openCh, closeCh, allowListMarker] of pairs) {
      const norm = [];
      const inv = [];
      for (let i = 0; i < chars.length; i++) {
        const ch = chars[i];
        if (ch === openCh) {
          if (inv.length > 0) {
            const j = inv.pop();
            chars[j] = openCh;
            chars[i] = closeCh;
          } else {
            norm.push(i);
          }
        } else if (ch === closeCh) {
          if (norm.length > 0) {
            norm.pop();
          } else {
            if (allowListMarker) {
              const prev = chars[i - 1] || " ";
              const prev2 = chars[i - 2] || " ";
              const next = chars[i + 1] || " ";
              if (isWordChar(prev) && (i === 1 || !isWordChar(prev2)) && /\s/.test(next)) {
                continue;
              }
            }
            inv.push(i);
          }
        }
      }
    }
    return chars.join("");
  }

  /**
   * Clean a single logical line or reflowed paragraph for readable Hebrew display.
   */
  function cleanTextUnit(raw) {
    if (!raw) return "";
    let s = String(raw);

    // 1. Strip control bytes, Bidi markers, Private Use Area Wingdings, and <#N#> tags
    s = s.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\u00AD\u200B\u200E\u200F\u202A-\u202E\uFEFF]/g, "");
    s = s.replace(/[\uF0B7\uF0A7]/g, "• ");
    s = s.replace(/[\uE000-\uF8FF]/g, "");
    s = s.replace(/<\s*#\d+#\s*>/g, " ");
    s = s.replace(/\u2014/g, "-");

    // 2. Net-HaMishpat single-line Bidi wrap glitches BEFORE stack bracket resolution
    s = s.replace(/^\s*([.,;:?!]*)\)\(([^()]+)$/, "($2)$1");
    s = s.replace(/^\s*([.,;:?!]*)\)([^()]+)\(([^()]+)$/, (_, punct, before, after) => {
      const b = before.trim();
      const words = after.trim().split(/\s+/).filter(Boolean);
      if (words.length <= 4) {
        return `${b} (${words.join(" ")})${punct}`;
      }
      return `${b} (${words[0]}) ${words.slice(1).join(" ")}${punct}`;
    });
    s = s.replace(/\(([^();]+)\s*;\)([\u05D0-\u05EA]+)/g, "($1 $2);");

    // 3. Displaced leading punctuation / geresh on RTL transcript lines
    s = s.replace(/^\.(\d{1,3})(?=\s|$)/, "$1.");
    s = s.replace(/^:\s*(בעניין|נוכחים|הנדון|תאריך)(?=[^\u05D0-\u05EA]|$)/, "$1:");
    s = s.replace(/^:\s*([\u05D0-\u05EA"״׳'0-9][^\n:]{0,65})$/, "$1:");
    s = s.replace(
      /^(\.,|\.\?|\?!|[.?!])\s*([\u05D0-\u05EA"״׳'].*[\u05D0-\u05EA0-9"״׳'\)])$/,
      (_, lead, body) => {
        const endMark = lead.includes("?") ? "?" : lead.includes("!") ? "!" : ".";
        return `${body}${endMark}`;
      }
    );
    s = s.replace(/^'([\u05D0-\u05EA][^\n']*?(?:ואח|אלוביץ|גולאנד))$/, "$1'");

    // 4. Repair inverted (), [], {} pairs
    s = repairBrackets(s);

    // 5. Unambiguous court OCR double-yod / prefix typos (no JS \b around Hebrew!)
    s = s.replace(/(^|[^\u05D0-\u05EA])תייפ(?=\s*\d)/g, '$1ת"פ');
    s = s.replace(/(^|[^\u05D0-\u05EA])עוהייד(?=[^\u05D0-\u05EA]|$)/g, '$1עוה"ד');
    s = s.replace(/(^|[^\u05D0-\u05EA])עוייד(?=[^\u05D0-\u05EA]|$)/g, '$1עו"ד');
    s = s.replace(/(^|[^\u05D0-\u05EA])בייכ(?=[^\u05D0-\u05EA]|$)/g, '$1ב"כ');
    s = s.replace(/(^|[^\u05D0-\u05EA])טלי(?=\s*0(?:[23489]|5\d|7\d)-)/g, "$1טל'");

    // 6. Reversed exhibit slashes ("/נ4638" -> "נ/4638") & detached abbreviation geresh
    s = s.replace(/(^|\s)\/([\u05EA\u05E0])(\d+)/g, "$1$2/$3");
    s = s.replace(
      /(^|[^\u05D0-\u05EA])(כב|מרח|רח|טל|פקס|עמ|סע|ח"כ|ד"ר|פרופ|רפ"ק|סנ"צ|תנ"צ|נצ"מ|רנ"צ)\s+'(?=[\u05D0-\u05EA0-9:])/g,
      "$1$2' "
    );

    // 7. Doubled delimiters & ":"/";" collisions ("03-3924600: ;פקס" -> "03-3924600; פקס")
    s = s.replace(/:\s*;\s*(?=פקס)/g, "; ");
    s = s.replace(/([:;])\s*[:;]+/g, "$1 ");

    // 8. Bracket inner/outer spacing & statutory year hyphen ("התשל"א-, 1971" -> "התשל"א-1971")
    s = s.replace(/([(\[{])\s+/g, "$1");
    s = s.replace(/\s+\.\s*([)\]}])/g, "$1.");
    s = s.replace(/\s+([)\]}])/g, "$1");
    s = s.replace(/([)\]}])(?=[\u05D0-\u05EAA-Za-z0-9])/g, "$1 ");
    s = s.replace(/([\u05D0-\u05EA])([(\[])(?=[\u05D0-\u05EA]{2,})/g, "$1 $2");
    s = s.replace(/([\u05D0-\u05EA"״׳'])-,\s*(\d{4})/g, "$1-$2");

    // 9. General punctuation spacing, Hebrew-digit spacing, and inline hyphen cleanup
    s = s.replace(/\s+([,.;:?!])/g, "$1");
    s = s.replace(/([,;])(?=[\u05D0-\u05EAA-Za-z0-9])/g, "$1 ");
    s = s.replace(/([^0-9]):(?=[\u05D0-\u05EAA-Za-z])/g, "$1: ");
    s = s.replace(/:(?=\d{2,3}-)/g, ": ");
    s = s.replace(/טל'(?=\d)/g, "טל' ");
    s = s.replace(/([\u05D0-\u05EA]{2,})\.(?=[\u05D0-\u05EA]{2,})/g, "$1. ");
    s = s.replace(/([\u05D0-\u05EA])(\d)/g, "$1 $2");
    s = s.replace(/([\u05D0-\u05EA])-\s+([\u05D0-\u05EA])/g, "$1-$2");
    s = s.replace(/-\s*נ\s+ג\s+ד\s*-?/g, " - נגד - ");

    return s.replace(/\s{2,}/g, " ").trim();
  }

  /**
   * Convert raw extracted text file content into structured divider/line render items.
   * When rawMode is true, strips only NUL bytes and preserves original [Lxxxx] lines verbatim.
   */
  function formatDocumentItems(rawText, rawMode) {
    const lines = String(rawText || "").split(/\r?\n/);
    const items = [];

    if (rawMode) {
      for (let i = 0; i < lines.length; i++) {
        const line = lines[i].replace(/\x00/g, "");
        if (!line || line.startsWith("=== DOC_ID:")) continue;
        const pageMatch = line.match(/^===\s*PDF_PAGE=(\S+)\s+PROTO_PAGE=(\S+)\s*===$/);
        if (pageMatch) {
          const pdfP = pageMatch[1];
          const protoP = pageMatch[2];
          items.push({
            type: "divider",
            text: protoP && protoP !== "?" ? `עמוד PDF ${pdfP}  |  עמוד פרוטוקול ${protoP}` : `עמוד PDF ${pdfP}`,
          });
          continue;
        }
        const lm = line.match(/^\[L(\d+)\]\s?(.*)$/);
        items.push({
          type: "line",
          num: lm ? String(parseInt(lm[1], 10)) : "",
          text: lm ? lm[2] : line,
          isPara: false,
        });
      }
      return items;
    }

    // Detect word-per-line extraction (ignoring standalone margin line numbers & <#N#> bookmark tokens)
    const sampleBody = [];
    for (let i = 0; i < lines.length && sampleBody.length < 120; i++) {
      const ln = lines[i].trim();
      if (!ln || ln.startsWith("===")) continue;
      const bodyTok = ln.replace(/^\[L\d+\]\s?/, "").replace(/\x00/g, "").trim();
      if (!bodyTok || /^(?:\d{1,5}|[<>]|#\d+#)$/.test(bodyTok)) continue;
      sampleBody.push(bodyTok);
    }
    const shortTokens = sampleBody.filter((tok) => tok.length <= 14 && !tok.includes(" ")).length;
    const isWordPerLine = sampleBody.length >= 25 && shortTokens >= sampleBody.length * 0.55;

    let wordBuf = [];
    let paraNum = 0;
    let currentProtoPage = "?";

    const flushWordBuf = () => {
      if (!wordBuf.length) return;
      const cleaned = cleanTextUnit(wordBuf.join(" "));
      wordBuf = [];
      if (!cleaned) return;
      paraNum++;
      items.push({
        type: "line",
        num: String(paraNum),
        text: cleaned,
        isPara: true,
      });
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].replace(/\x00/g, "");
      if (!line || line.startsWith("=== DOC_ID:")) continue;

      const pageMatch = line.match(/^===\s*PDF_PAGE=(\S+)\s+PROTO_PAGE=(\S+)\s*===$/);
      if (pageMatch) {
        flushWordBuf();
        const pdfP = pageMatch[1];
        currentProtoPage = pageMatch[2] || "?";
        items.push({
          type: "divider",
          text:
            currentProtoPage !== "?"
              ? `עמוד PDF ${pdfP}  |  עמוד פרוטוקול ${currentProtoPage}`
              : `עמוד PDF ${pdfP}`,
        });
        continue;
      }

      const lm = line.match(/^\[L(\d+)\]\s?(.*)$/);
      const lnum = lm ? String(parseInt(lm[1], 10)) : "";
      let body = (lm ? lm[2] : line).trim();

      // Skip 3-line Net-HaMishpat <#N#> bookmark triplet
      if (body === "<" && i + 2 < lines.length) {
        const next1 = (lines[i + 1] || "").replace(/^\[L\d+\]\s?/, "").trim();
        const next2 = (lines[i + 2] || "").replace(/^\[L\d+\]\s?/, "").trim();
        if (/^#\d+#$/.test(next1) && next2 === ">") {
          i += 2;
          continue;
        }
      }
      if (/^<\s*#\d+#\s*>$/.test(body)) continue;

      if (isWordPerLine) {
        if (!body) continue;
        const prevTok = wordBuf.length ? wordBuf[wordBuf.length - 1] : "";
        const shouldFlushBefore =
          wordBuf.length >= 2 &&
          (/^(?:\d{1,3}\.|\.\d{1,3})(?:\s|$)/.test(body) ||
            /^:\s*בעניין$/.test(body) ||
            (body === "בקשה" && /(?:הנאשמים|המשיבים|בעניין)/.test(prevTok)) ||
            body === "החלטה");

        if (shouldFlushBefore) {
          flushWordBuf();
        }

        wordBuf.push(body);

        const shouldFlushAfter =
          (/[.!?]$/.test(body) && wordBuf.length >= 8) ||
          (body === "הנאשמים" && prevTok === ";") ||
          /^[.;]\s*הנאשמים$/.test(body);

        if (shouldFlushAfter) {
          flushWordBuf();
        }
        continue;
      }

      // Line-by-line mode (protocols & decisions): merge 2-line split speaker headers
      if (i + 1 < lines.length) {
        const nextRaw = lines[i + 1].replace(/\x00/g, "");
        if (!nextRaw.startsWith("===")) {
          const nextLm = nextRaw.match(/^\[L(\d+)\]\s?(.*)$/);
          const nextBody = (nextLm ? nextLm[2] : nextRaw).trim();
          const looksLikeSplitSpeaker =
            (body.endsWith("-") || (body.length > 0 && body.length < 30 && /^(?:כב'|עו"ד|העד|העדה)/.test(body))) &&
            /^:\s*[\u05D0-\u05EA][^\n:]{1,25}$/.test(nextBody);
          if (looksLikeSplitSpeaker) {
            body = body.endsWith("-") ? `${body}${nextBody.slice(1).trim()}:` : `${body} ${nextBody.slice(1).trim()}:`;
            i++;
          }
        }
      }

      // Skip standalone PDF margin line numbers (1..38) inside numbered protocol pages
      if (currentProtoPage !== "?" && /^(?:[1-9]|[12]\d|3[0-8])$/.test(body)) {
        continue;
      }

      const cleanedLine = cleanTextUnit(body);
      if (!cleanedLine && body) continue;
      items.push({
        type: "line",
        num: lnum,
        text: cleanedLine,
        isPara: false,
      });
    }

    flushWordBuf();
    return items;
  }

  window.COURT_TEXT_NORMALIZER = {
    repairBrackets,
    cleanTextUnit,
    formatDocumentItems,
  };
})();
