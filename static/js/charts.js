function colors() {
  const dark = document.documentElement.getAttribute('data-theme') === 'dark';
  return {
    primary: dark ? '#60A5FA' : '#1E3A8A',
    accent: '#3B82F6',
    green: '#10B981',
    amber: '#F59E0B',
    red: '#EF4444',
    grid: dark ? 'rgba(226,232,240,.16)' : 'rgba(15,23,42,.08)',
    text: dark ? '#E2E8F0' : '#0F172A'
  }
}
function baseOptions() {
  const c = colors();
  return {
    responsive: true,
    scales: {
      x: { grid: { color: c.grid }, ticks: { color: c.text } },
      y: { grid: { color: c.grid }, ticks: { color: c.text } }
    },
    plugins: {
      legend: { labels: { color: c.text } }
    }
  }
}
window.renderDashboardCharts = function() {
  const c = colors();
  const line = document.getElementById('revenueLine');
  if (line) {
    new Chart(line, {
      type: 'line',
      data: {
        labels: ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],
        datasets: [{
          label: 'Revenue',
          data: [5,7,6,9,8,10,12,9,11,13,14,16],
          borderColor: c.accent,
          backgroundColor: 'transparent',
          tension: .35,
          borderWidth: 3
        }]
      },
      options: baseOptions()
    });
  }
  const pie = document.getElementById('complaintPie');
  if (pie) {
    new Chart(pie, {
      type: 'pie',
      data: {
        labels: ['Sanitation','Noise','Illegal','Infrastructure'],
        datasets: [{
          data: [24, 16, 12, 8],
          backgroundColor: [c.accent, c.green, c.amber, c.red]
        }]
      },
      options: { responsive: true }
    });
  }
  const bar = document.getElementById('licenseBar');
  if (bar) {
    new Chart(bar, {
      type: 'bar',
      data: {
        labels: ['Active','Expired'],
        datasets: [{
          label: 'Licenses',
          data: [120, 15],
          backgroundColor: [c.green, c.red]
        }]
      },
      options: baseOptions()
    });
  }
}

window.renderBusinessCharts = function(monthly) {
  const c = colors();
  const line = document.getElementById('bizPayLine');
  if (line) {
    new Chart(line, {
      type: 'line',
      data: {
        labels: ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],
        datasets: [{
          label: 'Payments',
          data: monthly || [],
          borderColor: c.green,
          backgroundColor: 'transparent',
          tension: .35,
          borderWidth: 3
        }]
      },
      options: baseOptions()
    });
  }
}
