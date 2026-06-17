"use client";

import React, { useState } from 'react';
import { Database, Lock, User, ArrowRight, AlertCircle } from 'lucide-react';
import { useRouter } from 'next/navigation';

const API_BASE = "http://localhost:8000";

export default function Login() {
  const router = useRouter();
  const [isLogin, setIsLogin] = useState(true);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (isLogin) {
        // Login Flow (OAuth2 form data)
        const formData = new URLSearchParams();
        formData.append("username", email);
        formData.append("password", password);

        const res = await fetch(`${API_BASE}/api/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: formData.toString()
        });
        
        const data = await res.json();
        
        if (res.ok && data.access_token) {
          localStorage.setItem('dc_token', data.access_token);
          router.push('/');
        } else {
          setError(data.detail || 'Login failed. Check credentials.');
        }
      } else {
        // Register Flow
        const res = await fetch(`${API_BASE}/api/auth/register`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, password, full_name: '' })
        });
        
        const data = await res.json();
        
        if (res.ok) {
          // Auto login after register
          setIsLogin(true);
          setError('');
          alert('Registration successful! Please login.');
        } else {
          setError(data.detail || 'Registration failed.');
        }
      }
    } catch (err) {
      setError('Network error. Could not connect to API Gateway.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex-1 flex items-center justify-center min-h-screen bg-background text-foreground bg-[#09090b]">
      <div className="w-full max-w-md p-8 bg-zinc-900 border border-border rounded-xl shadow-2xl">
        <div className="flex flex-col items-center justify-center mb-8">
          <Database className="w-12 h-12 text-emerald-500 mb-4" />
          <h1 className="text-xl font-bold tracking-wider uppercase text-white">Data Copilot</h1>
          <p className="text-sm text-zinc-400 mt-1">Enterprise Analytics Gateway</p>
        </div>

        {error && (
          <div className="mb-6 p-3 bg-red-950/30 border border-red-900/50 rounded flex items-start space-x-3 text-red-400 text-sm">
            <AlertCircle className="w-5 h-5 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label className="block text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-2">Email Identity</label>
            <div className="relative">
              <User className="absolute left-3 top-2.5 w-4 h-4 text-zinc-500" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full bg-zinc-950 border border-zinc-800 text-white rounded pl-10 pr-3 py-2 text-sm focus:outline-none focus:border-emerald-500 transition-colors"
                placeholder="analyst@enterprise.com"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-2">Secure Cipher</label>
            <div className="relative">
              <Lock className="absolute left-3 top-2.5 w-4 h-4 text-zinc-500" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full bg-zinc-950 border border-zinc-800 text-white rounded pl-10 pr-3 py-2 text-sm focus:outline-none focus:border-emerald-500 transition-colors"
                placeholder="••••••••"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-bold py-2.5 rounded text-sm transition-colors flex items-center justify-center space-x-2 disabled:opacity-50"
          >
            <span>{loading ? 'AUTHENTICATING...' : (isLogin ? 'SECURE LOGIN' : 'INITIALIZE ACCOUNT')}</span>
            {!loading && <ArrowRight className="w-4 h-4" />}
          </button>
        </form>

        <div className="mt-6 text-center">
          <button
            onClick={() => setIsLogin(!isLogin)}
            className="text-xs text-zinc-500 hover:text-white transition-colors"
          >
            {isLogin ? "No identity? Request clearance (Register)" : "Return to active gateway (Login)"}
          </button>
        </div>
      </div>
    </div>
  );
}
