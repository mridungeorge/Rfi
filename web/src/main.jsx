import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import './styles.css';

// Motion only hides what it will reveal once script is running; without script everything shows.
document.documentElement.classList.add('js');

createRoot(document.getElementById('root')).render(<App />);
