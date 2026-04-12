package com.v2free.app;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.google.android.material.card.MaterialCardView;

import java.util.ArrayList;
import java.util.List;

public class PortfolioAdapter extends RecyclerView.Adapter<PortfolioAdapter.ViewHolder> {

    private List<PortfolioPosition> positions = new ArrayList<>();
    private OnPositionClickListener listener;

    public interface OnPositionClickListener {
        void onPositionClick(PortfolioPosition position);
        void onDeleteClick(PortfolioPosition position);
    }

    public void setOnPositionClickListener(OnPositionClickListener listener) {
        this.listener = listener;
    }

    public void setPositions(List<PortfolioPosition> positions) {
        this.positions = positions;
        notifyDataSetChanged();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        View view = LayoutInflater.from(parent.getContext())
                .inflate(R.layout.item_portfolio, parent, false);
        return new ViewHolder(view);
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        PortfolioPosition pos = positions.get(position);
        holder.bind(pos);
    }

    @Override
    public int getItemCount() {
        return positions.size();
    }

    class ViewHolder extends RecyclerView.ViewHolder {
        MaterialCardView card;
        TextView tickerText, companyText, strategyText;
        TextView sharesText, entryText, currentText;
        TextView pnlText, pnlPctText;
        TextView amountText, dateText;
        View deleteBtn;

        ViewHolder(@NonNull View itemView) {
            super(itemView);
            card = itemView.findViewById(R.id.portfolioCard);
            tickerText = itemView.findViewById(R.id.portfolioTicker);
            companyText = itemView.findViewById(R.id.portfolioCompany);
            strategyText = itemView.findViewById(R.id.portfolioStrategy);
            sharesText = itemView.findViewById(R.id.portfolioShares);
            entryText = itemView.findViewById(R.id.portfolioEntry);
            currentText = itemView.findViewById(R.id.portfolioCurrent);
            pnlText = itemView.findViewById(R.id.portfolioPnl);
            pnlPctText = itemView.findViewById(R.id.portfolioPnlPct);
            amountText = itemView.findViewById(R.id.portfolioAmount);
            dateText = itemView.findViewById(R.id.portfolioDate);
            deleteBtn = itemView.findViewById(R.id.portfolioDeleteBtn);
        }

        void bind(PortfolioPosition pos) {
            tickerText.setText(pos.ticker);
            companyText.setText(pos.company);
            strategyText.setText(pos.strategy);
            sharesText.setText(String.format("%.2f acciones", pos.shares));
            entryText.setText(String.format("$%.2f", pos.entryPrice));
            currentText.setText(String.format("$%.2f", pos.currentPrice));

            // P&L coloring
            int pnlColor = pos.pnl >= 0 ? 0xFF00ff41 : 0xFFff3b30;
            pnlText.setTextColor(pnlColor);
            pnlPctText.setTextColor(pnlColor);
            pnlText.setText(String.format("%s$%.2f", pos.pnl >= 0 ? "+" : "", pos.pnl));
            pnlPctText.setText(String.format("(%s%.1f%%)", pos.pnlPct >= 0 ? "+" : "", pos.pnlPct));

            amountText.setText(String.format("Invertido: $%.2f", pos.amount));
            dateText.setText(pos.entryDate);

            int strokeColor = pos.pnl >= 0 ? 0xFF00ff41 : 0xFFff3b30;
            card.setStrokeColor(strokeColor);
            card.setStrokeWidth(1);

            card.setOnClickListener(v -> {
                if (listener != null) listener.onPositionClick(pos);
            });

            deleteBtn.setOnClickListener(v -> {
                if (listener != null) listener.onDeleteClick(pos);
            });
        }
    }
}
