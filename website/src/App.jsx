import { useEffect, useState } from 'react';
import { HashRouter as Router, Routes, Route, useLocation } from 'react-router-dom';
import Home from './pages/Home';
import Changelog from './pages/Changelog';
import './index.css';

function AnimatedRoutes() {
  const location = useLocation();
  const [displayLocation, setDisplayLocation] = useState(location);
  const [stage, setStage] = useState('enter');

  useEffect(() => {
    if (location.pathname === displayLocation.pathname) {
      return;
    }
    setStage('leave');
    const timer = setTimeout(() => {
      window.scrollTo(0, 0);
      setDisplayLocation(location);
      setStage('enter');
    }, 520);
    return () => clearTimeout(timer);
  }, [location, displayLocation]);

  return (
    <div key={displayLocation.pathname} className={`page-stage page-stage--${stage}`}>
      <Routes location={displayLocation}>
        <Route path="/" element={<Home />} />
        <Route path="/changelog" element={<Changelog />} />
      </Routes>
    </div>
  );
}

function App() {
  useEffect(() => {
    const handleMouseMove = (e) => {
      document.documentElement.style.setProperty('--x', `${e.clientX}px`);
      document.documentElement.style.setProperty('--y', `${e.clientY}px`);
    };
    window.addEventListener('mousemove', handleMouseMove);
    return () => window.removeEventListener('mousemove', handleMouseMove);
  }, []);
  return (
    <Router>
      <AnimatedRoutes />
    </Router>
  );
}

export default App;
