// node --test tests/arayuz.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function ekran(ad, bas, son, mocks) {
    const html = fs.readFileSync(path.join(__dirname, '../backend', ad + '.html'), 'utf8');
    const a = html.indexOf(bas), b = html.indexOf(son, a);
    assert.ok(a >= 0 && b > a);
    const eleman = {};
    const ctx = vm.createContext({
        document: { getElementById: id => eleman[id] ??= {} },
        eleman, console, ...mocks
    });
    vm.runInContext(html.slice(a, b), ctx);
    return ctx;
}

test('Panel eski bekleyeni bulur, mükerrer uyarmaz ve araç kararlarını ayırır', async () => {
    const olay = {}, ses = [];
    const rows = [{LogID:15, OnayDurumu:1}, {LogID:12, OnayDurumu:0}];
    const p = ekran('panel', 'async function loglariGetir', 'async function tespitGonder', {
        panelSira:0, panelBaglamAnahtari:null, bekleyenKimlikler:new Set(), sonKarar:null, sonLoglar:[],
        EventSource:class { addEventListener(k, v) { olay[k] = v; } },
        sesliUyariCal:t=>ses.push(t.LogID), bildirimGoster(){}, bipCal(){},
        fetch:async url=>({ok:true, json:async()=>url.includes('sunum-baglami') ? null : url.includes('sayisi') ? {toplam:rows.length}
            : url.includes('bekleyen') ? rows.filter(t=>!t.OnayDurumu) : rows})
    });
    p.canliBaglantiyiBaslat();
    await p.loglariGetir();
    assert.equal(p.eleman.metricToplam.textContent, 2);
    assert.deepEqual(ses,[12]);
    rows.unshift({LogID:16, OnayDurumu:0});
    await Promise.all([olay.tespit(),p.loglariGetir()]);
    rows[2].OnayDurumu=2;
    olay.onay({data:JSON.stringify(rows[2])});
    await p.loglariGetir();
    assert.match(p.eleman.statusBanner.className,/active-ramp/);
    rows.unshift({LogID:17, OnayDurumu:1});
    await p.loglariGetir();
    assert.deepEqual(ses,[12,16]);
});

test('Eski rapor yanıtı son seçimi değiştiremez',async()=>{
    const r=ekran('rapor','let raporSira',"document.getElementById('aralik')",{
        fetch:async url=>({ok:true,json:async()=>({toplamTespit:url.includes('gun=7&')?7:30})})
    });
    await Promise.all([r.raporuYukle(7,'tumu'),r.raporuYukle(30,'tumu')]);
    assert.equal(r.eleman.kToplam.textContent,30);
});

test('Başka araç seçilince önceki karar gösterilmez',async()=>{
    const sonuc=[];
    const s=ekran('sofor','async function onayGonder','let sorguSirasi',{
        aktifLogID:1,seciliOtobusID:1,sonucGoster:m=>sonuc.push(m),
        fetch:async()=>({ok:true,json:async()=>({mesaj:'eski'})})
    });
    const istek=s.onayGonder(true);
    s.seciliOtobusID=2;
    s.aktifLogID=2;
    await istek;
    assert.deepEqual(sonuc,[]);
});

test('Panel eski taleplerin sesini yeni durakla karıştırmaz', async () => {
    const ses = [];
    const rows = [
        {LogID: 20, DurakAdi: 'Türkiye', Plaka: '55 A', OnayDurumu: 0},
        {LogID: 12, DurakAdi: 'Canik Belediyesi', Plaka: '55 A', OnayDurumu: 0}
    ];
    const p = ekran('panel', 'async function loglariGetir', 'async function tespitGonder', {
        panelSira: 0, panelBaglamAnahtari:null, bekleyenKimlikler: new Set(), sonKarar: null, sonLoglar: [],
        sesliUyariCal: t => ses.push(t.DurakAdi), bildirimGoster(){}, bipCal(){},
        fetch: async url => ({ok:true, json:async()=>url.includes('sunum-baglami') ? null : url.includes('sayisi') ? {toplam:2} : rows})
    });
    await p.loglariGetir();
    assert.deepEqual(ses, ['Türkiye']);
});

test('Sunum paneli masaüstü aracı ve başlangıç sınırını izler', async () => {
    const olay = {}, ses = [];
    let baglam = {OtobusID: 1, BaslangicLogID: 150};
    const eski = {LogID:142, OtobusID:10, DurakAdi:'Canik Belediyesi', Plaka:'55 SBB 107', OnayDurumu:0};
    const yeni = {LogID:151, OtobusID:1, DurakAdi:'Türkiş', Plaka:'55 SBB 011', OnayDurumu:0};
    let rows = [eski];
    const p = ekran('panel', 'async function loglariGetir', 'async function tespitGonder', {
        panelSira:0, panelBaglamAnahtari:null, bekleyenKimlikler:new Set(), sonKarar:null, sonLoglar:[],
        EventSource:class { addEventListener(k,v) { olay[k]=v; } },
        sesliUyariCal:t=>ses.push(t.LogID), bildirimGoster(){}, bipCal(){},
        fetch:async url=>({ok:true,json:async()=>{
            if (url.includes('sunum-baglami')) return baglam;
            if (url.includes('sayisi')) return {toplam:rows.length};
            if (url.includes('otobus_id=')) return rows.filter(x=>x.OtobusID === Number(url.split('otobus_id=')[1]) && x.OnayDurumu===0);
            if (url.includes('bekleyen')) return rows.filter(x=>x.OnayDurumu===0);
            return rows;
        }})
    });
    p.canliBaglantiyiBaslat();
    await p.loglariGetir();
    assert.equal(p.eleman.statusTitle.textContent, 'SEÇİLİ ARAÇTA YENİ TALEP YOK');
    assert.match(p.eleman.statusDesc.textContent, /bekleyen kayıtlar: 1/);
    assert.deepEqual(ses, []);
    rows.unshift(yeni);
    await olay.tespit();
    assert.match(p.eleman.statusDesc.innerHTML, /Türkiş/);
    assert.deepEqual(ses, [151]);
    yeni.OnayDurumu = 1;
    olay.onay({data:JSON.stringify({LogID:151, OnayDurumu:1})});
    await p.loglariGetir();
    baglam = {OtobusID:10, BaslangicLogID:150};
    await olay.sunum_baglami();
    assert.equal(p.eleman.statusTitle.textContent, 'SEÇİLİ ARAÇTA YENİ TALEP YOK');
    assert.deepEqual(ses, [151]);
    rows.unshift({LogID:152, OtobusID:10, DurakAdi:'Atakum', Plaka:'55 SBB 107', OnayDurumu:0});
    await olay.tespit();
    assert.match(p.eleman.statusDesc.innerHTML, /Atakum/);
    assert.deepEqual(ses, [151, 152]);
});

test('Sunum durumu okunamazsa eski uyarıyı doğrulanmış gibi göstermez', async () => {
    const p = ekran('panel', 'async function loglariGetir', 'async function tespitGonder', {
        panelSira:0, panelBaglamAnahtari:null, bekleyenKimlikler:new Set(), sonKarar:null, sonLoglar:[],
        console:{error(){}}, sesliUyariCal(){}, bildirimGoster(){}, bipCal(){},
        fetch:async url=>({ok:!url.includes('sunum-baglami'),json:async()=>[]})
    });
    await p.loglariGetir();
    assert.equal(p.eleman.statusTitle.textContent, 'TALEP DURUMU ALINAMADI');
    assert.equal(p.eleman.statusBadge.textContent, 'BAĞLANTI HATASI');
});

test('Yeni konuşma önceki zamanlanmış durağın sesini iptal eder', () => {
    let next = 0;
    const timers = new Map(), soylendi = [];
    const p = ekran('panel', 'let sesAcik = false', 'function bildirimGoster', {
        window: {speechSynthesis: {cancel(){}, speak: m => soylendi.push(m.text)}},
        SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
        setTimeout: fn => { timers.set(++next, fn); return next; },
        clearTimeout: id => timers.delete(id)
    });
    vm.runInContext('sesAcik = true', p);
    p.sesliUyariCal({DurakAdi:'Canik Belediyesi'});
    p.sesliUyariCal({DurakAdi:'Türkiye'});
    for (const fn of timers.values()) fn();
    assert.equal(soylendi.length, 1);
    assert.match(soylendi[0], /Türkiye/);
});

test('Web durağı kaydeder ve masaüstünün değiştirdiği seçimi alır', async () => {
    let ortak = null;
    const p = ekran('panel', 'let durakKaydediliyor = false', 'function simulasyonSecenekleriniCiz', {
        fetch: async (_url, opts = {}) => {
            if (opts.method === 'PUT') ortak = JSON.parse(opts.body).DurakID;
            return {ok: true, json: async () => ({DurakID: ortak})};
        }
    });
    p.eleman.selectDurak = {value:'25'};
    assert.equal(await p.durakSeciminiKaydet(), true);
    assert.equal(ortak, 25);
    ortak = 4;
    await p.seciliDuragiYukle();
    assert.equal(p.eleman.selectDurak.value, '4');
});
