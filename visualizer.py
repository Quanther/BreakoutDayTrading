import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
from datetime import datetime, timedelta
import json
import os
from typing import List
import streamlit as st
from config import Config, CandleData, Trade

class TradingVisualizer:
    def __init__(self):
        self.data_dir = Config.DATA_DIR
    
    def create_candlestick_chart(self, symbol: str, candles: List[CandleData], 
                                trade: Trade = None) -> go.Figure:
        """Create candlestick chart with trade markers"""
        df = pd.DataFrame([{
            'timestamp': c.timestamp,
            'open': c.open,
            'high': c.high,
            'low': c.low,
            'close': c.close,
            'volume': c.volume
        } for c in candles])
        
        # Create subplots with secondary y-axis for volume
        fig = make_subplots(
            rows=2, cols=1,
            shared_xaxis=True,
            vertical_spacing=0.05,
            subplot_titles=(f'{symbol} - 5 Min Chart', 'Volume'),
            row_width=[0.7, 0.3]
        )
        
        # Candlestick chart
        fig.add_trace(
            go.Candlestick(
                x=df['timestamp'],
                open=df['open'],
                high=df['high'],
                low=df['low'],
                close=df['close'],
                name=symbol
            ),
            row=1, col=1
        )
        
        # Volume bars
        fig.add_trace(
            go.Bar(
                x=df['timestamp'],
                y=df['volume'],
                name='Volume',
                marker_color='rgba(158,202,225,0.8)'
            ),
            row=2, col=1
        )
        
        # Add trade markers if provided
        if trade:
            # Entry marker
            fig.add_trace(
                go.Scatter(
                    x=[trade.entry_time],
                    y=[trade.entry_price],
                    mode='markers',
                    marker=dict(
                        symbol='triangle-up',
                        size=15,
                        color='green'
                    ),
                    name='Entry',
                    showlegend=True
                ),
                row=1, col=1
            )
            
            # Exit marker (if trade is closed)
            if trade.exit_price and trade.exit_time:
                color = 'green' if trade.pnl > 0 else 'red'
                fig.add_trace(
                    go.Scatter(
                        x=[trade.exit_time],
                        y=[trade.exit_price],
                        mode='markers',
                        marker=dict(
                            symbol='triangle-down',
                            size=15,
                            color=color
                        ),
                        name='Exit',
                        showlegend=True
                    ),
                    row=1, col=1
                )
            
            # Stop loss and take profit lines
            fig.add_hline(
                y=trade.stop_loss,
                line_dash="dash",
                line_color="red",
                annotation_text="Stop Loss",
                row=1, col=1
            )
            
            fig.add_hline(
                y=trade.take_profit,
                line_dash="dash",
                line_color="green",
                annotation_text="Take Profit",
                row=1, col=1
            )
        
        fig.update_layout(
            title=f'{symbol} Trading Chart',
            yaxis_title='Price ($)',
            xaxis_rangeslider_visible=False,
            height=800,
            showlegend=True
        )
        
        return fig
    
    def create_performance_dashboard(self) -> go.Figure:
        """Create performance dashboard"""
        trades_file = f"{self.data_dir}/trades.json"
        if not os.path.exists(trades_file):
            return go.Figure().add_annotation(text="No trade data available")
        
        with open(trades_file, 'r') as f:
            trades = json.load(f)
        
        df = pd.DataFrame(trades)
        df['entry_time'] = pd.to_datetime(df['entry_time'])
        df['pnl_cumulative'] = df['pnl'].cumsum()
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Cumulative P&L', 'Win/Loss Distribution', 
                          'Daily P&L', 'Trade Volume'),
            specs=[[{"secondary_y": False}, {"type": "pie"}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Cumulative P&L
        fig.add_trace(
            go.Scatter(
                x=df['entry_time'],
                y=df['pnl_cumulative'],
                mode='lines',
                name='Cumulative P&L',
                line=dict(color='blue', width=2)
            ),
            row=1, col=1
        )
        
        # Win/Loss pie chart
        wins = len(df[df['pnl'] > 0])
        losses = len(df[df['pnl'] < 0])
        
        fig.add_trace(
            go.Pie(
                labels=['Wins', 'Losses'],
                values=[wins, losses],
                name="Win/Loss"
            ),
            row=1, col=2
        )
        
        # Daily P&L
        df['date'] = df['entry_time'].dt.date
        daily_pnl = df.groupby('date')['pnl'].sum().reset_index()
        
        colors = ['green' if pnl >= 0 else 'red' for pnl in daily_pnl['pnl']]
        
        fig.add_trace(
            go.Bar(
                x=daily_pnl['date'],
                y=daily_pnl['pnl'],
                name='Daily P&L',
                marker_color=colors
            ),
            row=2, col=1
        )
        
        # Trade volume
        symbol_counts = df['symbol'].value_counts()
        
        fig.add_trace(
            go.Bar(
                x=symbol_counts.index,
                y=symbol_counts.values,
                name='Trades per Symbol'
            ),
            row=2, col=2
        )
        
        fig.update_layout(
            title='Trading Performance Dashboard',
            height=800,
            showlegend=True
        )
        
        return fig