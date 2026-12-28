package com.bmo.companion.data

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import androidx.core.content.ContextCompat

object DeviceLocation {
    @Volatile
    private var latitude: Double? = null

    @Volatile
    private var longitude: Double? = null

    fun refresh(context: Context) {
        if (!hasPermission(context)) {
            return
        }
        val manager = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager ?: return
        val best = newest(
            lastKnown(manager, LocationManager.GPS_PROVIDER),
            lastKnown(manager, LocationManager.NETWORK_PROVIDER),
            lastKnown(manager, LocationManager.PASSIVE_PROVIDER),
        ) ?: return
        latitude = best.latitude
        longitude = best.longitude
    }

    fun coordinates(): Pair<Double, Double>? {
        val lat = latitude ?: return null
        val lon = longitude ?: return null
        return lat to lon
    }

    fun hasPermission(context: Context): Boolean {
        val fine = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION)
        val coarse = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION)
        return fine == PackageManager.PERMISSION_GRANTED || coarse == PackageManager.PERMISSION_GRANTED
    }

    private fun lastKnown(manager: LocationManager, provider: String): Location? {
        return try {
            if (manager.isProviderEnabled(provider)) manager.getLastKnownLocation(provider) else null
        } catch (_: SecurityException) {
            null
        } catch (_: IllegalArgumentException) {
            null
        }
    }

    private fun newest(vararg locations: Location?): Location? {
        return locations.filterNotNull().maxByOrNull { it.time }
    }
}
