import { useState, useEffect } from 'react';
import animeInstance from 'animejs/lib/anime.es.js';
const anime = animeInstance.default || animeInstance;
import { Link } from 'react-router-dom';
import iconImg from '../assets/rgb_wheel.ico';
import previewImg from '../assets/preview.png';
import { fetchLatestAndReleases } from '../utils/releases';

function Home() {
  const [downloadUrl, setDownloadUrl] = useState('https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest');
  const [versionText, setVersionText] = useState('Download v4.1');
  const [repoStats, setRepoStats] = useState({ stars: 0, latestDownloads: 0, forks: 0, lastUpdated: 'N/A' });

  useEffect(() => {
    // Coordinated animation sequence
    let pendingStats = null;
    let animsDone = false;

    function runStatsTicker() {
      if (!pendingStats || !animsDone) return;
      const { stars, downloads, forks } = pendingStats;
      const statObj = { s: 0, d: 0, f: 0 };
      anime({
        targets: statObj,
        s: stars,
        d: downloads,
        f: forks,
        round: 1,
        easing: 'easeOutQuint',
        duration: 2500,
        update: function () {
          const sEl = document.getElementById('stat-stars');
          const dEl = document.getElementById('stat-dl');
          const fEl = document.getElementById('stat-forks');
          if (sEl) sEl.textContent = statObj.s;
          if (dEl) dEl.textContent = statObj.d;
          if (fEl) fEl.textContent = statObj.f;
        }
      });
    }

    // Step 1: Typewriter for "Unlock Your Laptop's"
    // Step 2: Gaussian blur fade-in for "True Colors"
    // Step 3: 1s pause then number spin-up
    anime.timeline({ loop: false })
      .add({
        targets: '.hero h1 .letter',
        opacity: [0, 1],
        easing: 'linear',
        duration: 100,
        delay: anime.stagger(50, { start: 300 })
      })
      .add({
        targets: '.grad-reveal',
        opacity: [0, 1],
        filter: ['blur(16px)', 'blur(0px)'],
        easing: 'easeOutQuad',
        duration: 500,
        complete: function () {
          // 1s after True Colors fades in, spin up numbers
          setTimeout(function () {
            animsDone = true;
            runStatsTicker();
          }, 1000);
        }
      });

    // Add scroll animation observer
    const observer = new IntersectionObserver((entries) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add('visible');
        }
      });
    }, { threshold: 0.1 });

    const animatedElements = document.querySelectorAll('.anim-scroll');
    animatedElements.forEach(el => observer.observe(el));

    const controller = new AbortController();

    // Fetch latest release and repo stats
    Promise.all([
      fetchLatestAndReleases(controller.signal),
      fetch('https://api.github.com/repos/AFcoder10/4-Zone-Keyboard-RGB-Toolkit', { cache: 'no-store', signal: controller.signal })
        .then(r => (r.ok ? r.json() : null))
        .catch(err => {
          if (err.name === 'AbortError') throw err;
          return null;
        })
    ])
      .then(([{ latestRelease }, repoData]) => {
        let latestDls = 0;
        if (latestRelease) {
          const exeAsset =
            latestRelease.assets?.find(asset => asset.name.endsWith('.exe') && !asset.name.includes('Setup')) ||
            latestRelease.assets?.find(asset => asset.name.endsWith('.exe'));
          if (exeAsset) {
            setDownloadUrl(exeAsset.browser_download_url);
          } else if (latestRelease.html_url) {
            setDownloadUrl(latestRelease.html_url);
          }
          if (latestRelease.tag_name) {
            setVersionText(`Download ${latestRelease.tag_name}`);
          }
          latestDls = latestRelease.assets?.reduce((sum, asset) => sum + asset.download_count, 0) || 0;
        }

        if (repoData && !repoData.message) {
          const updatedDate = new Date(repoData.pushed_at || repoData.updated_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
          setRepoStats(prev => ({ ...prev, lastUpdated: updatedDate }));
          pendingStats = {
            stars: repoData.stargazers_count || 0,
            downloads: latestDls,
            forks: repoData.forks_count || 0
          };
          runStatsTicker();
        }
      })
      .catch(err => {
        if (err.name === 'AbortError') return;
        console.error("Failed to fetch Github stats:", err);
      });

    return () => {
      animatedElements.forEach(el => observer.unobserve(el));
      controller.abort();
    };
  }, []);

  return (
    <>
      <nav>
        <div className="nav-inner">
          <Link to="/" className="nav-logo">
            <img src={iconImg} alt="4-Zone RGB Toolkit" width="24" height="24" />
            <span>4-Zone RGB Toolkit</span>
          </Link>
          <div className="nav-links">
            <a href="#" onClick={(e) => { e.preventDefault(); document.getElementById('whats-new').scrollIntoView({ behavior: 'smooth' }); }}>v4.1</a>
            <a href="#" onClick={(e) => { e.preventDefault(); document.getElementById('features').scrollIntoView({ behavior: 'smooth' }); }}>Features</a>
            <Link to="/changelog">Changelog</Link>
            <a href="https://discord.gg/ecKwmsDBXg" target="_blank" rel="noreferrer">Discord</a>
            <a href={downloadUrl} className="nav-cta">{versionText}</a>
          </div>
        </div>
      </nav>

      <header className="hero">
        <div className="hero-inner">
          <p className="eyebrow anim" style={{ '--d': 0 }}>v4.1 Out Now · Open-source &amp; Free forever</p>
          <h1 style={{ '--d': 1 }}>
            {"Unlock Your Laptop's".split('').map((char, index) => <span key={`a-${index}`} className="letter" style={{ opacity: 0 }}>{char === ' ' ? '\u00A0' : char}</span>)}
            <br />
            <span className="grad grad-reveal" style={{ opacity: 0, filter: "blur(16px)" }}>True Colors</span>
          </h1>
          <p className="subtitle anim" style={{ '--d': 2 }}>Hardware &amp; software RGB control, custom sequence builder, and community marketplace built for Lenovo LOQ and Legion laptops.</p>
          <div className="hero-btns anim" style={{ '--d': 3 }}>
            <a href={downloadUrl} className="btn-fill">{versionText}</a>
            <Link to="/changelog" className="btn-outline">View Changelog</Link>
            <a href="https://discord.gg/ecKwmsDBXg" target="_blank" rel="noreferrer" className="btn-outline" style={{ marginLeft: '10px' }}>Join Discord</a>
          </div>

          <div className="stats-bar anim" style={{ '--d': 4 }}>
            <div className="stat-item">
              <span className="stat-value" id="stat-stars">0</span>
              <span className="stat-label">⭐ Stars</span>
            </div>
            <div className="stat-item">
              <span className="stat-value" id="stat-dl">0</span>
              <span className="stat-label">📥 Latest Downloads</span>
            </div>
            <div className="stat-item">
              <span className="stat-value" id="stat-forks">0</span>
              <span className="stat-label">🔄 Forks</span>
            </div>
            <div className="stat-item">
              <span className="stat-value">{repoStats.lastUpdated}</span>
              <span className="stat-label">⏰ Last Updated</span>
            </div>
          </div>
        </div>
      </header>

      <section className="showcase anim-scroll">
        <img src={previewImg} alt="4-Zone RGB Toolkit v4.1 UI preview" />
      </section>

      <section id="whats-new" className="highlights">
        <h2 className="anim-scroll">What&apos;s New in v4.1</h2>
        <p className="features-lead anim-scroll">Lighter, sharper, and ready for the holidays.</p>
        <div className="highlights-grid">
          <div className="highlight-card anim-scroll">
            <span className="highlight-tag">New Effect</span>
            <h3>Christmas Lights Mode</h3>
            <p>Classic 4-LED combination controller cycling every 5s across Steady On, Chasing, Twinkle, Alternate Flash, and Fade In/Out with holiday palettes.</p>
          </div>
          <div className="highlight-card anim-scroll">
            <span className="highlight-tag">Memory Fix</span>
            <h3>~500 MB Lighter Footprint</h3>
            <p>Eliminated eager OpenBLAS startup threads and lazy-loaded Ambient &amp; Audio engines so idle RAM drops from 550+ MB down to ~24 MB.</p>
          </div>
          <div className="highlight-card anim-scroll">
            <span className="highlight-tag">Polish</span>
            <h3>Rounded Corners &amp; Reliability</h3>
            <p>Restored crisp 12px frameless rounded corners on Windows 11 alongside mobile slot, boot splash, and thread-safe API snapshot fixes.</p>
          </div>
          <div className="highlight-card anim-scroll">
            <span className="highlight-tag">Builder &amp; Cloud</span>
            <h3>Effect Builder &amp; Marketplace 1.0</h3>
            <p>Create zero-pause multi-frame sequences visually or via JSON, and browse, preview, or share presets on Community Marketplace.</p>
          </div>
        </div>
      </section>

      <section id="features" className="features">
        <h2 className="anim-scroll">Features</h2>
        <p className="features-lead anim-scroll">All the controls you need — nothing you don&apos;t.</p>

        <div className="glossary-grid">
          <div className="glossary-col anim-scroll">
            <h3>Hardware Modes</h3>
            <p className="col-desc">Zero CPU usage. Processed directly by the keyboard controller.</p>
            <ul className="feature-list">
              <li><strong>Off</strong> — Complete darkness for distraction-free work.</li>
              <li><strong>Static</strong> — Solid, uninterrupted color across all zones.</li>
              <li><strong>Breath</strong> — Gentle pulsing effect of a single color.</li>
              <li><strong>Smooth</strong> — Seamless transitions between primary colors.</li>
              <li><strong>Wave</strong> — Classic RGB wave effect traversing the keyboard.</li>
            </ul>

            <h3 className="mt-xl">Builder, Marketplace &amp; Utilities</h3>
            <p className="col-desc">Built-in tools and automation for a seamless experience.</p>
            <ul className="feature-list">
              <li><strong>Effect Builder</strong> — Design custom 4-zone loops with per-frame timing, gradients, and instant hardware preview.</li>
              <li><strong>Community Marketplace</strong> — Discover, preview, and download presets or custom sequences shared by users.</li>
              <li><strong>Cinema Mode &amp; Display Sync</strong> — Auto-dims on fullscreen video and turns off LEDs when your display sleeps or locks.</li>
              <li><strong>Auto-Launch &amp; System Tray</strong> — Starts silently with Windows and stays out of the way.</li>
              <li><strong>Auto-Off on Battery</strong> — Conserves laptop power when unplugged.</li>
              <li><strong>Global Hotkeys</strong> — Switch lighting modes, presets, or brightness from anywhere.</li>
            </ul>
          </div>

          <div className="glossary-col anim-scroll">
            <h3>Software Modes</h3>
            <p className="col-desc">Highly reactive lighting powered by optimized software algorithms.</p>
            <ul className="feature-list">
              <li><strong>Ambient Screen Color</strong> — Low-latency screen sync with smooth zone blending and flash transient punch.</li>
              <li><strong>Live Audio Visualizer</strong> — Smooth, beat-reactive lighting mapped dynamically to your system audio output.</li>
              <li><strong>Custom Sequence</strong> — Play back custom multi-frame keyframe loops created in Effect Builder.</li>
              <li><strong>Smooth Wave</strong> — Fluid gradient sweep across all 4 zones with custom palettes and Fill Mode wipes.</li>
              <li><strong>Reactive Typing</strong> — Per-key zone ripple and fade animations triggered as you type.</li>
              <li><strong>Lightning</strong> — Atmospheric storm flashes with clean white highlights.</li>
              <li><strong>Battery Visualizer</strong> — Live charge-level gauge mapped across the keyboard zones.</li>
              <li><strong>Mouse-Reactive Aura</strong> — Lights up keyboard zones matching your cursor position.</li>
              <li><strong>Temperature</strong> — Dynamic thermal color indicator driven by CPU/GPU temperatures.</li>
              <li><strong>Party</strong> — Energetic rhythm cycling across zones.</li>
              <li><strong>Realistic Fire</strong> — Warm flickering flame simulation across zones.</li>
              <li><strong>Scanner (Cylon)</strong> — Smooth sweeping visor sweep across all 4 zones.</li>
              <li><strong>Aurora Borealis</strong> — Slow, organic northern lights color drift.</li>
              <li><strong>Meteor Shower</strong> — Streaks of light darting across the keyboard.</li>
              <li><strong>Christmas Lights</strong> — Classic 4-LED holiday controller shuffling Steady, Chasing, Twinkle, Alternate Flash, and Fade modes.</li>
            </ul>
          </div>
        </div>
      </section>

      <section className="star-section anim-scroll">
        <p>If you like this project, consider giving it a</p>
        <a href="https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit" target="_blank" rel="noreferrer" className="star-link">⭐ Star on GitHub</a>
      </section>

      <footer>
        <span>© 2026 AFcoder10 · GPL-3.0 License</span>
      </footer>
    </>
  );
}

export default Home;
