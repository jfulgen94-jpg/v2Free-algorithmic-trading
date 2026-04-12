package com.v2free.app;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import java.util.List;
import java.util.Locale;

/**
 * RecyclerView adapter for signal cards.
 */
public class SignalAdapter extends RecyclerView.Adapter<SignalAdapter.ViewHolder> {

    private final List<Signal> signals;
    private OnSignalClickListener clickListener;

    public interface OnSignalClickListener {
        void onSignalClick(Signal signal);
    }

    public void setOnSignalClickListener(OnSignalClickListener listener) {
        this.clickListener = listener;
    }

    public SignalAdapter(List<Signal> signals) {
        this.signals = signals;
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        View v = LayoutInflater.from(parent.getContext())
                .inflate(R.layout.item_signal, parent, false);
        return new ViewHolder(v);
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder h, int pos) {
        Signal s = signals.get(pos);

        h.tickerBadge.setText(s.ticker);
        h.companyName.setText(s.name);
        h.sectorText.setText(s.sector);

        // Score — show with appropriate precision
        if (s.score > 10) {
            h.scoreValue.setText(String.format(Locale.US, "%.1f", s.score));
        } else {
            h.scoreValue.setText(String.format(Locale.US, "%.3f", s.score));
        }

        h.priceValue.setText(String.format(Locale.US, "$%.2f", s.price));
        h.pullbackValue.setText(String.format(Locale.US, "%.1f%%", s.pullback));
        h.rsiValue.setText(String.format(Locale.US, "%.1f", s.rsi));
        h.entryValue.setText(String.format(Locale.US, "$%.2f", s.entry));
        h.stopValue.setText(String.format(Locale.US, "$%.2f", s.stopLoss));
        h.targetValue.setText(String.format(Locale.US, "$%.2f", s.target));
        h.rrValue.setText(s.ratioRR);

        // Click to show chart
        h.itemView.setOnClickListener(v -> {
            if (clickListener != null) clickListener.onSignalClick(s);
        });
    }

    @Override
    public int getItemCount() {
        return signals.size();
    }

    static class ViewHolder extends RecyclerView.ViewHolder {
        final TextView tickerBadge, companyName, sectorText;
        final TextView scoreValue, priceValue, pullbackValue, rsiValue;
        final TextView entryValue, stopValue, targetValue, rrValue;

        ViewHolder(View v) {
            super(v);
            tickerBadge = v.findViewById(R.id.tickerBadge);
            companyName = v.findViewById(R.id.companyName);
            sectorText = v.findViewById(R.id.sectorText);
            scoreValue = v.findViewById(R.id.scoreValue);
            priceValue = v.findViewById(R.id.priceValue);
            pullbackValue = v.findViewById(R.id.pullbackValue);
            rsiValue = v.findViewById(R.id.rsiValue);
            entryValue = v.findViewById(R.id.entryValue);
            stopValue = v.findViewById(R.id.stopValue);
            targetValue = v.findViewById(R.id.targetValue);
            rrValue = v.findViewById(R.id.rrValue);
        }
    }
}
