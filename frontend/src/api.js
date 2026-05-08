import axios from 'axios'
export const getAnalysis = (ticker, period='6mo') => axios.get(`/api/analyze/${ticker}?period=${period}`)
export const getChart    = (ticker, period='6mo') => axios.get(`/api/chart/${ticker}?period=${period}`)
export const getScan     = (tickers, period='6mo') => axios.get(`/api/scan?tickers=${tickers.join(',')}&period=${period}`)
export const getOptions  = (ticker, expiryIdx=0)  => axios.get(`/api/options/${ticker}?expiry_index=${expiryIdx}`)
