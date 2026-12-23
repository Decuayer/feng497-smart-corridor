import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../models.dart';
import '../widgets.dart';
import 'intersection_screen.dart';

/// OpenStreetMap with the lights (pilots coloured by queue), and the emergency vehicles with
/// their remaining route.
class MapScreen extends StatelessWidget {
  const MapScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final markers = <Marker>[];
    for (final light in s.lights.values) {
      final view = s.views[light.id];
      final point = LatLng(light.lat, light.lon);
      if (view == null || !light.isPilot) {
        // Lights without live data: small grey dots, like the web dashboard.
        markers.add(Marker(
          point: point,
          width: 12,
          height: 12,
          child: const DecoratedBox(
            decoration: BoxDecoration(color: Colors.grey, shape: BoxShape.circle),
          ),
        ));
        continue;
      }
      markers.add(Marker(
        point: point,
        width: 54,
        height: 54,
        child: GestureDetector(
          onTap: () => Navigator.of(context).push(
            MaterialPageRoute<void>(builder: (_) => IntersectionScreen(iid: light.id)),
          ),
          child: Tooltip(
            message: '${light.name}: ${view.status}',
            child: Container(
              decoration: BoxDecoration(
                color: view.status == 'online' ? queueColor(view.totalQueueM) : statusColor(view.status),
                shape: BoxShape.circle,
                border: Border.all(color: Colors.white, width: 2),
              ),
              alignment: Alignment.center,
              child: Text(
                view.totalQueueM.toStringAsFixed(0),
                style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 12),
              ),
            ),
          ),
        ),
      ));
    }

    final lines = <Polyline>[];
    for (final e in s.emergencies) {
      final pts = <LatLng>[
        if (e.lat != null && e.lon != null) LatLng(e.lat!, e.lon!),
        for (final id in e.next)
          if (s.lights[id] != null) LatLng(s.lights[id]!.lat, s.lights[id]!.lon),
      ];
      if (pts.length >= 2) {
        lines.add(Polyline(points: pts, strokeWidth: 5, color: const Color(0xFFD64545)));
      }
      if (e.lat != null && e.lon != null) {
        markers.add(Marker(
          point: LatLng(e.lat!, e.lon!),
          width: 40,
          height: 40,
          child: Icon(
            e.kind == 'fire' ? Icons.fire_truck : Icons.local_hospital,
            color: const Color(0xFFD64545),
            size: 34,
          ),
        ));
      }
    }

    return Stack(
      children: [
        FlutterMap(
          options: const MapOptions(
            initialCenter: LatLng(38.4285, 27.139),
            initialZoom: 14,
          ),
          children: [
            TileLayer(
              urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
              userAgentPackageName: 'tr.edu.izmir.corridor.mobile',
            ),
            PolylineLayer(polylines: lines),
            MarkerLayer(markers: markers),
          ],
        ),
        const Positioned(
          right: 6,
          bottom: 4,
          child: Text(
            '© OpenStreetMap contributors',
            style: TextStyle(fontSize: 10, backgroundColor: Color(0xB3FFFFFF), color: Colors.black87),
          ),
        ),
      ],
    );
  }
}
