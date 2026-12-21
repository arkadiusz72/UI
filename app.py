if "items_df" in locals() and not items_df.empty:
        st.markdown("#### Pokrycie progu `min_stan` (TOP najniższe)")
        chart_df = items_df.nsmallest(6, "ratio_min")[["sku", "nazwa", "ratio_min"]].copy()
        chart_df["kolor_statusu"] = chart_df["ratio_min"].apply(
            lambda r: "BRAK" if r <= 0 else ("NISKI" if r < 1.0 else "OK")
        )

        color_scale = alt.Scale(
            domain=["BRAK", "NISKI", "OK"],
            range=["#f43f5e", "#f59e0b", "#10b981"],
        )

        chart = (
            alt.Chart(chart_df)
            .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6)
            .encode(
                x=alt.X("ratio_min:Q", title="Stosunek stan / min_stan"),
                y=alt.Y("sku:N", sort="-x", title="SKU"),
                color=alt.Color(
                    "kolor_statusu:N",
                    scale=color_scale,
                    legend=alt.Legend(title="Status"),
                ),
                tooltip=["sku", "nazwa", "ratio_min", "kolor_statusu"],
            )
            .properties(height=240)
        )
        st.altair_chart(chart, use_container_width=True)
