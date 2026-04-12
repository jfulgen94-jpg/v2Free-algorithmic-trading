package com.v2free.app;

import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.animation.AlphaAnimation;
import android.view.animation.Animation;
import android.view.animation.AnimationSet;
import android.view.animation.TranslateAnimation;
import android.widget.ImageView;
import android.widget.TextView;

import androidx.appcompat.app.AppCompatActivity;

public class SplashActivity extends AppCompatActivity {

    private static final int SPLASH_DURATION = 2500;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_splash);

        // Animate icon
        ImageView icon = findViewById(R.id.splashIcon);
        AnimationSet iconAnim = new AnimationSet(true);
        AlphaAnimation fadeIn = new AlphaAnimation(0f, 1f);
        fadeIn.setDuration(800);
        TranslateAnimation slideUp = new TranslateAnimation(0, 0, 60, 0);
        slideUp.setDuration(800);
        iconAnim.addAnimation(fadeIn);
        iconAnim.addAnimation(slideUp);
        icon.startAnimation(iconAnim);

        // Animate title
        TextView title = findViewById(R.id.splashTitle);
        AlphaAnimation titleFade = new AlphaAnimation(0f, 1f);
        titleFade.setDuration(600);
        titleFade.setStartOffset(400);
        titleFade.setFillAfter(true);
        title.setAlpha(0f);
        title.startAnimation(titleFade);

        // Animate subtitle
        TextView subtitle = findViewById(R.id.splashSubtitle);
        AlphaAnimation subFade = new AlphaAnimation(0f, 1f);
        subFade.setDuration(600);
        subFade.setStartOffset(700);
        subFade.setFillAfter(true);
        subtitle.setAlpha(0f);
        subtitle.startAnimation(subFade);

        // Navigate to main after delay
        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            startActivity(new Intent(SplashActivity.this, MainActivity.class));
            overridePendingTransition(android.R.anim.fade_in, android.R.anim.fade_out);
            finish();
        }, SPLASH_DURATION);
    }
}
