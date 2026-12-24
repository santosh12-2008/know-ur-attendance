import React from 'react';

/**
 * Catches render errors anywhere below it. Without this, a single thrown error in any
 * component unmounts the whole React tree and the user sees a blank white page.
 */
export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error('UI crash caught by ErrorBoundary:', error, info?.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    const message = String(this.state.error?.message || this.state.error);
    return (
      <div style={{ maxWidth: 560, margin: '64px auto', padding: 24, fontFamily: 'system-ui, sans-serif' }}>
        <div style={{ border: '1px solid #fecaca', background: '#fef2f2', borderRadius: 16, padding: 24 }}>
          <h2 style={{ margin: 0, color: '#991b1b', fontSize: 18 }}>Something went wrong on this page</h2>
          <p style={{ color: '#7f1d1d', fontSize: 13, marginTop: 8 }}>
            Your data is safe. Please go back and try again; if it keeps happening, send this message to the CR.
          </p>
          <pre style={{ whiteSpace: 'pre-wrap', fontSize: 11, background: '#fff', padding: 10, borderRadius: 8, border: '1px solid #fecaca', color: '#991b1b' }}>{message}</pre>
          <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
            <button onClick={() => this.setState({ error: null })} style={{ padding: '8px 14px', borderRadius: 10, border: '1px solid #fecaca', background: '#fff', cursor: 'pointer', fontWeight: 700 }}>Try again</button>
            <button onClick={() => window.location.reload()} style={{ padding: '8px 14px', borderRadius: 10, border: 0, background: '#dc2626', color: '#fff', cursor: 'pointer', fontWeight: 700 }}>Reload page</button>
          </div>
        </div>
      </div>
    );
  }
}
