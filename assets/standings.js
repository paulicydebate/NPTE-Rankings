// Use the existing season aggregates and filters for both table layouts.
const renderStandings = (() => {
    const byId = id => document.getElementById(id);
    const board = byId('standings');
    const small = matchMedia('(max-width: 900px)');
    const points = row => row['Points Earned'].toFixed(2);
    const names = row => [row['Debater 1'],row['Debater 2']].filter(Boolean).map(escHtml).join(' &amp; ');
    const tabs = document.querySelectorAll('.tabs button');
    let selected, full = false, visible = [];
    const toggle = document.createElement('button');
    toggle.id = 'layoutToggle';
    document.querySelector('.filters').append(toggle);
    toggle.onclick = () => { full = !full; filterData(); };
    small.addEventListener('change', () => filterData());
    tabs.forEach(tab => tab.onclick = () => {
        byId('viewMode').value = tab.dataset.view;
        byId('searchInput').value = '';
        currentSortColumn = 'points';
        currentSortDirection = 'desc';
        onViewModeChange();
    });

    function breakdown(row) {
        const logs = row.logs;
        const threshold = logs.length < 4 ? 'Any positive result will raise this total.'
            : 'A new result must beat ' + points(logs[3]) + ' to raise this total.';
        const events = logs.map((log, i) => {
            const width = 100 * log['Points Earned'] / Math.max(0.01, logs[0]['Points Earned']);
            return `${i === 4 ? '<hr><h4>Outside the total</h4>' : ''}
              <div class="event"><div class="spread"><span>${escHtml(log.Tournament.replace(/ - 20\d\d$/, ''))}</span>
              <b>${points(log)}</b></div>
              ${i < 4 ? '<div class="track"><div style="width:'+width+'%"></div></div>' : ''}</div>`;
        }).join('');
        return `<div class="intro"><h4>National rank &nbsp; #${row.rank}</h4>
            <h2>${names(row)}</h2><small>${escHtml(row.School)}</small>
            <div class="score">${points(row)} <span>NPTE points</span></div>
            <small>${row['Prelim Wins']}–${row['Prelim Losses']} prelims · ${row['Prelim Win %']}% · ${row.Titles} titles</small>
            </div><div class="inside"><h4>Best four results</h4>${events}<hr>
            <small>${threshold}</small><div class="actions">
            <button onclick="openModal('seasonPoints',${jsArg(row.Team)},${jsArg(row.Year)})">Season details</button>
            <button onclick="openModal('team',${jsArg(row.Team)})">Team history</button>
            <button onclick="openModal('school',${jsArg(row.School)})">School</button></div></div>`;
    }

    board.onclick = event => {
        const button = event.target.closest('[data-index]');
        if (!button) return;
        const index = button.dataset.index;
        selected = small.matches && selected === visible[index] ? null : visible[index];
        filterData();
        board.querySelector('[data-index="'+index+'"]').focus();
    };

    return (data, season) => {
        visible = data;
        const teams = currentViewMode === 'teams' && season !== 'All';
        const mode = byId('viewMode');
        byId('headline').textContent = currentViewMode === 'teams' ? 'National rankings'
            : mode.selectedOptions[0].textContent.split(' (')[0].replace('🏆 ', '');
        tabs.forEach(tab => tab.setAttribute('aria-pressed', tab.dataset.view === currentViewMode));
        byId('stats').textContent = teams
            ? data.length + ' teams · ' + new Set(data.map(r => r.School)).size + ' schools · ' +
              new Set(data.flatMap(r => r.logs.map(l => l.Tournament))).size + ' tournaments'
            : data.length + ' results';
        toggle.hidden = !teams;
        toggle.textContent = full ? 'Compact view' : 'Full table';
        board.hidden = !teams || full;
        byId('legacy').hidden = !board.hidden;
        if (board.hidden) return false;
        if (!data.includes(selected)) selected = null;
        const active = selected || (!small.matches && data[0]);
        const sort = (key, label) => '<button onclick="handleSort(\''+key+'\')">'+label+
            (currentSortColumn === key ? (currentSortDirection === 'desc' ? ' ↓' : ' ↑') : '')+'</button>';
        const rows = data.map((row, i) => `
            <button class="entry" data-index="${i}" aria-pressed="${row === active}">
              <b>${row.rank}</b><span><b>${names(row)}</b>${trophySpan(getSeasonTitles(row.Year,row['Debater 1'],row['Debater 2']))}
              <small>${escHtml(row.School)}</small></span>
              <span>${row['Prelim Wins']}–${row['Prelim Losses']}</span><span>${row.Titles}</span>
              <b class="points">${points(row)}</b>
            </button>${small.matches && active === row ? '<div>'+breakdown(row)+'</div>' : ''}`).join('');
        board.innerHTML = data.length ? `<div class="list">
            <div class="entry labels"><span>Rank</span><span>Team</span><span>Prelim W–L</span>
            ${sort('titles','Titles')}${sort('points','Pts')}</div>${rows}</div>
            ${!small.matches ? '<aside>'+breakdown(active)+'</aside>' : ''}` : '<p>No matches. Try another name or season.</p>';
        return true;
    };
})();
