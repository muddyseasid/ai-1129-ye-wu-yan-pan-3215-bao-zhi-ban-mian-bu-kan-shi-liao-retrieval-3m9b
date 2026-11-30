function formatMetric(report) {
    return new Set(report.results.map(row => row.edition)).size;
}
function renderCandidate(row) {
    const entry = element('button', null, 'issue candidate');
    entry.type = 'button';
    const slug = element('small', [row.published, row.edition, `版 ${row.page}`].join(' · '));
    entry.append(slug, element('strong', row.title), element('span', row.archive_excerpt));
    if (row.continuation?.quote) entry.append(element('span', '跨版整句 · 可逐段回读', 'seam-flag'));
    else if (row.continuation) entry.append(element('span', '跨版整句待核', 'seam-flag pending'));
    return entry;
}
function quoteBlock(quote) {
    const box = element('div', null, 'seam-quote');
    box.append(element('p', `引文：${quote.phrase}`, 'seam-phrase'));
    const list = element('ol', null, 'seam-pieces');
    for (const piece of quote.pieces) {
        const item = element('li');
        item.append(element('small', `${piece.published} · ${piece.edition} · 版 ${piece.page} · 段 ${piece.start}–${piece.end}`),
                    element('span', piece.text));
        if (!piece.verified) item.classList.add('unverified');
        list.append(item);
    }
    box.append(list);
    return box;
}
function seamChain(continuation) {
    const box = element('div', null, 'seam-chain');
    box.append(element('p', `拼接版面：${continuation.pages.join(' → ')}`, 'seam-pages'));
    if (continuation.quote) box.append(quoteBlock(continuation.quote));
    if (continuation.note) box.append(element('p', continuation.note, 'seam-note'));
    return box;
}
function describeCandidate(row) {
    const article = element('div', null, 'issue-note');
    if (row.archive_excerpt) {
        const original = Array.from(row.archive_excerpt);
        const extract = element('blockquote');
        let cursor = 0;
        const spans = (row.citations || []).slice().sort((a, b) => a.start - b.start || b.end - a.end);
        for (const span of spans) {
            const quoted = original.slice(span.start, span.end).join('');
            if (span.start < cursor || span.end <= span.start || quoted !== span.text) continue;
            extract.append(document.createTextNode(original.slice(cursor, span.start).join('')));
            extract.append(element('mark', quoted));
            cursor = span.end;
        }
        extract.append(document.createTextNode(original.slice(cursor).join('')));
        article.append(extract);
    }
    article.append(element('cite', row.source));
    if (row.continuation) article.append(seamChain(row.continuation));
    if (row.corrections?.length) {
        const chain = element('ol', null, 'errata-chain');
        for (const ref of row.corrections) {
            const link = element('li');
            const kind = ref.relationship === 'corrects' ? '勘误' : '补充';
            link.append(element('small', `${kind} · ${ref.published} · ${ref.edition}`), element('strong', ref.title));
            chain.append(link);
        }
        article.append(chain);
    }
    return article;
}
function pendingSeams(report) {
    const rows = report?.pending_seams || [];
    if (!rows.length) return null;
    const box = element('div', null, 'pending-seams');
    box.append(element('h4', '待核接缝'));
    const list = element('ul');
    for (const seam of rows) {
        list.append(element('li', `${seam.from} → ${seam.to}：${(seam.reasons || []).join('、') || '证据不足'}`));
    }
    box.append(list);
    return box;
}
