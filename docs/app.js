const get = id => document.getElementById(id);
const machine = get('machine'), minute = get('minute');
function render({windows,runs:[first,replay]}) {
  for(const id of new Set(windows.map(row=>row[0]))) machine.add(new Option(`Machine 0${id}`,id));
  function draw(){
    const rows = windows.filter(row=>row[0]===+machine.value);
    minute.max = rows.length-1;
    const sum = column=>rows.reduce((n,row)=>n+row[column],0);
    const peak = Math.max(...rows.map(row=>row[4]));
    get('stats').innerHTML = [['Samples',sum(2).toLocaleString('en-US')],['Windows',rows.length],['Above 80°C',sum(4)],['Peak / min',peak]]
      .map(([label,n])=>`<div>${label}<b>${n}</b></div>`).join('');
    const selected = +minute.value;
    document.querySelector('svg').innerHTML = rows.map((row,i)=>{
      const height = row[4]*170/Math.max(1,peak);
      return `<rect x="${8*i}" y="${180-height}" width="6" height="${height}" fill="#007970"/>`;
    }).join('')+`<rect x="${selected*8}" width="6" height="180" fill="#eb691e" opacity=".8"/>`;
    const [,time,count,mean,spikes] = rows[selected];
    get('detail').textContent = `Minute ${time/60} · ${count} readings · ${mean.toFixed(2)}°C average · ${spikes} above 80°C`;
  }
  machine.onchange = minute.oninput = draw;
  draw();
  const compare = get('compare');
  function report(open){
    compare.setAttribute('aria-expanded',open);
    compare.textContent = open?'Hide comparison':'Compare runs';
    get('result').innerHTML = `First pass: ${first.sent-first.unique} duplicates skipped, ${first.late} late readings logged, ${first.unique-first.late} readings aggregated.`;
    if(open) get('result').innerHTML += `<br>After ${replay.sent} more deliveries: ${replay.unique-first.unique} new IDs. Window hashes ${first.digest===replay.digest?'match':'differ'}.<br>First: <code>${first.digest}</code><br>Replay: <code>${replay.digest}</code>`;
  }
  report(false);
  compare.onclick = ()=>report(compare.getAttribute('aria-expanded')==='false');
}
fetch('snapshot.json').then(response=>response.json()).then(render).catch(()=>get('detail').textContent='Snapshot unavailable. Serve docs/ over HTTP.');
